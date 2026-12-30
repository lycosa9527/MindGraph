<script setup lang="ts">
/**
 * Personal library. All mixes every resource by time.
 * Category tabs keep chats, seminars, and diagrams in their own panes.
 */
import { computed, ref, watch } from 'vue'

import { ElInput } from 'element-plus'

import { LayoutGrid, List, Search } from '@lucide/vue'

import I18nTooltip from '@/components/common/I18nTooltip.vue'
import LibraryConversationClipViewer from '@/components/library/LibraryConversationClipViewer.vue'
import LibraryDiagramCardMenu from '@/components/library/LibraryDiagramCardMenu.vue'
import LibraryLearningSheetViewer from '@/components/library/LibraryLearningSheetViewer.vue'
import LibraryTeachingDesignViewer from '@/components/library/LibraryTeachingDesignViewer.vue'
import MyLibraryConversationPane from '@/components/library/MyLibraryConversationPane.vue'
import MyLibraryCourseResourcePane from '@/components/library/MyLibraryCourseResourcePane.vue'
import MyLibraryCourseShareDialog from '@/components/library/MyLibraryCourseShareDialog.vue'
import MyLibraryDiagramPane from '@/components/library/MyLibraryDiagramPane.vue'
import MyLibraryLearningSheetPane from '@/components/library/MyLibraryLearningSheetPane.vue'
import MyLibraryListHeader from '@/components/library/MyLibraryListHeader.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import MyLibraryTeachingDesignPane from '@/components/library/MyLibraryTeachingDesignPane.vue'
import { useNotifications } from '@/composables'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { provideMyLibraryViewMode } from '@/composables/sidebar/useMyLibraryViewMode'
import { useMyResourceLibraryPage } from '@/composables/sidebar/useMyResourceLibraryPage'
import { CourseFolderPackError, coursePackEntriesFromFiles } from '@/utils/courseResourceFolderPack'
import { replaceLibraryCourseUpload } from '@/utils/libraryCourseResources'
import type { MyLibraryViewMode } from '@/utils/myLibraryViewMode'

const VIEW_MODE_OPTIONS: Array<{
  mode: MyLibraryViewMode
  icon: typeof LayoutGrid
  labelKey: string
}> = [
  { mode: 'thumbnail', icon: LayoutGrid, labelKey: 'sidebar.resource.viewThumbnail' },
  { mode: 'list', icon: List, labelKey: 'sidebar.resource.viewList' },
]

const {
  t,
  DIAGRAM_SHEET_KINDS,
  SEMINAR_LIBRARY_KINDS,
  CONVERSATION_LIBRARY_KINDS,
  filters,
  filter,
  sheetKind,
  seminarKind,
  conversationKind,
  searchQuery,
  mixedResources,
  visibleGroups,
  isLoading,
  catalogComplete,
  hasAny,
  isSearching,
  hasVisible,
  viewerTitle,
  viewerFormat,
  viewerBlob,
  viewerDesign,
  exportingDesign,
  exportOpenDesign,
  clipViewer,
  kindLabel,
  filterLabel,
  sheetKindLabel,
  seminarKindLabel,
  conversationKindLabel,
  selectFilter,
  itemTitle,
  itemType,
  itemMeta,
  itemMembers,
  cardIconClass,
  cardIconLabel,
  canManage,
  canCopyDiagram,
  diagramMenuList,
  conversationFiled,
  conversationFolderOptions,
  diagramFolders,
  sheets,
  sheetsLoading,
  sheetsLoadFailed,
  clipsLoadFailed,
  courses,
  coursesLoading,
  coursesLoadFailed,
  designs,
  designsLoading,
  designsLoadFailed,
  removeDesign,
  upsertDesign,
  seminarsLoading,
  seminarsLoadFailed,
  diagramsLoadFailed,
  conversationsLoadFailed,
  conversationFoldersLoadFailed,
  diagramFoldersLoadFailed,
  removeSheet,
  upsertCourse,
  removeCourse,
  onCardCommand,
  openItem,
  closeViewer,
  onViewerFailed,
  replaceCourseId,
  replaceCourseFolderId,
  shareCourse,
  shareOpen,
} = useMyResourceLibraryPage()

const notify = useNotifications()
const replaceInput = ref<HTMLInputElement | null>(null)
const replaceFolderInput = ref<HTMLInputElement | null>(null)
const pendingReplaceId = ref('')

watch(replaceCourseId, (resourceId) => {
  if (!resourceId) {
    return
  }
  pendingReplaceId.value = resourceId
  replaceCourseId.value = ''
  replaceInput.value?.click()
})

watch(replaceCourseFolderId, (resourceId) => {
  if (!resourceId) {
    return
  }
  pendingReplaceId.value = resourceId
  replaceCourseFolderId.value = ''
  replaceFolderInput.value?.click()
})

async function replaceFromInput(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  const resourceId = pendingReplaceId.value
  input.value = ''
  pendingReplaceId.value = ''
  if (files.length === 0 || !resourceId) {
    return
  }
  try {
    const saved = await replaceLibraryCourseUpload(resourceId, coursePackEntriesFromFiles(files))
    if (!saved) {
      notify.errorKey('sidebar.resource.courseResourceReplaceFailed')
      return
    }
    upsertCourse(saved)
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
  await replaceFromInput(event)
}

async function onReplaceFolderPicked(event: Event): Promise<void> {
  await replaceFromInput(event)
}

const listLoadFailed = computed(
  () =>
    diagramsLoadFailed.value ||
    diagramFoldersLoadFailed.value ||
    conversationsLoadFailed.value ||
    conversationFoldersLoadFailed.value ||
    seminarsLoadFailed.value ||
    sheetsLoadFailed.value ||
    clipsLoadFailed.value ||
    coursesLoadFailed.value ||
    designsLoadFailed.value
)

const { viewMode, setViewMode } = provideMyLibraryViewMode()

const {
  visibleItems: visibleMixedResources,
  hasMoreVisible: mixedHasMore,
  revealMore: revealMixed,
} = useLibraryVisibleWindow(
  () => mixedResources.value,
  () => `${filter.value}:${searchQuery.value}`
)

const seminarItems = computed(() => visibleGroups.value[0]?.items ?? [])
const {
  visibleItems: visibleSeminarItems,
  hasMoreVisible: seminarHasMore,
  revealMore: revealSeminars,
} = useLibraryVisibleWindow(
  () => seminarItems.value,
  () => `${filter.value}:${seminarKind.value}:${searchQuery.value}`
)

const searchPending = computed(() => isSearching.value && !catalogComplete.value)
</script>

<template>
  <div
    class="my-library"
    :class="{ 'is-list': viewMode === 'list' }"
  >
    <header class="my-library-head">
      <h1><I18nText k="sidebar.recent.myLibrary" /></h1>
      <p><I18nText k="sidebar.recent.myLibraryLead" /></p>
    </header>

    <div class="my-library-toolbar">
      <div
        class="my-library-filters"
        role="tablist"
      >
        <button
          v-for="value in filters"
          :key="value"
          type="button"
          role="tab"
          class="my-library-filter"
          :class="{ 'is-on': filter === value }"
          :aria-selected="filter === value"
          @click="selectFilter(value)"
        >
          {{ filterLabel(value) }}
        </button>
      </div>
      <div class="my-library-tools">
        <div
          class="my-library-view"
          role="group"
          :aria-label="t('sidebar.resource.viewMode')"
        >
          <I18nTooltip
            v-for="option in VIEW_MODE_OPTIONS"
            :key="option.mode"
            :k="option.labelKey"
          >
            <button
              type="button"
              class="my-library-view-btn"
              :class="{ 'is-on': viewMode === option.mode }"
              :aria-pressed="viewMode === option.mode"
              :aria-label="t(option.labelKey)"
              @click="setViewMode(option.mode)"
            >
              <component
                :is="option.icon"
                :size="16"
              />
            </button>
          </I18nTooltip>
        </div>
        <ElInput
          v-model="searchQuery"
          class="my-library-search"
          clearable
          :placeholder="t('sidebar.resource.searchPlaceholder')"
        >
          <template #prefix>
            <Search :size="16" />
          </template>
        </ElInput>
      </div>
    </div>

    <div
      v-if="filter === 'diagram'"
      class="my-library-subfilters"
      role="tablist"
    >
      <button
        v-for="value in DIAGRAM_SHEET_KINDS"
        :key="value"
        type="button"
        role="tab"
        class="my-library-subfilter"
        :class="{ 'is-on': sheetKind === value }"
        :aria-selected="sheetKind === value"
        @click="sheetKind = value"
      >
        {{ sheetKindLabel(value) }}
      </button>
    </div>
    <div
      v-else-if="filter === 'seminar'"
      class="my-library-subfilters"
      role="tablist"
    >
      <button
        v-for="value in SEMINAR_LIBRARY_KINDS"
        :key="value"
        type="button"
        role="tab"
        class="my-library-subfilter"
        :class="{ 'is-on': seminarKind === value }"
        :aria-selected="seminarKind === value"
        @click="seminarKind = value"
      >
        {{ seminarKindLabel(value) }}
      </button>
    </div>
    <div
      v-else-if="filter === 'conversation'"
      class="my-library-subfilters"
      role="tablist"
    >
      <button
        v-for="value in CONVERSATION_LIBRARY_KINDS"
        :key="value"
        type="button"
        role="tab"
        class="my-library-subfilter"
        :class="{ 'is-on': conversationKind === value }"
        :aria-selected="conversationKind === value"
        @click="conversationKind = value"
      >
        {{ conversationKindLabel(value) }}
      </button>
    </div>

    <div class="my-library-body">
      <MyLibraryDiagramPane
        v-if="filter === 'diagram' && sheetKind !== 'learning_sheet'"
        :search-query="searchQuery"
        :sheet-kind="sheetKind"
      />
      <MyLibraryLearningSheetPane
        v-if="filter === 'diagram' && sheetKind !== 'canvas'"
        :search-query="searchQuery"
        :show-heading="sheetKind === 'all'"
        :sheets="sheets"
        :loading="sheetsLoading"
        :load-failed="sheetsLoadFailed"
        @deleted="removeSheet"
      />
      <MyLibraryTeachingDesignPane
        v-if="filter === 'teaching_design'"
        :search-query="searchQuery"
        :designs="designs"
        :loading="designsLoading"
        :load-failed="designsLoadFailed"
        @deleted="removeDesign"
        @renamed="upsertDesign"
      />
      <MyLibraryCourseResourcePane
        v-if="filter === 'course_resource'"
        :search-query="searchQuery"
        :courses="courses"
        :loading="coursesLoading"
        :load-failed="coursesLoadFailed"
        @saved="upsertCourse"
        @deleted="removeCourse"
      />
      <MyLibraryConversationPane
        v-if="filter === 'conversation'"
        :search-query="searchQuery"
        :conversation-kind="conversationKind"
      />
      <template v-if="filter === 'all'">
        <p
          v-if="diagramsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.diagramHistory.loadFailed" />
        </p>
        <p
          v-if="diagramFoldersLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.diagramHistory.foldersLoadFailed" />
        </p>
        <p
          v-if="conversationsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.chatHistory.loadFailed" />
        </p>
        <p
          v-if="conversationFoldersLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.chatHistory.foldersLoadFailed" />
        </p>
        <p
          v-if="seminarsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.seminarLoadFailed" />
        </p>
        <p
          v-if="sheetsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.learningSheetLoadFailed" />
        </p>
        <p
          v-if="clipsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.conversationClipLoadFailed" />
        </p>
        <p
          v-if="coursesLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.courseResourceLoadFailed" />
        </p>
        <p
          v-if="designsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.teachingDesignLoadFailed" />
        </p>
        <p
          v-if="isLoading && !hasAny"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="!hasAny && !listLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.empty" />
        </p>
        <p
          v-else-if="searchPending"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="isSearching && !hasVisible"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.searchEmpty" />
        </p>
        <template v-else-if="hasVisible">
          <MyLibraryListHeader v-if="viewMode === 'list'" />
          <div class="my-library-grid my-library-grid--all">
            <MyLibraryResourceCard
              v-for="item in visibleMixedResources"
              :key="`${item.kind}:${item.id}`"
              :kind="item.kind"
              :title="itemTitle(item)"
              :type-label="itemType(item)"
              :updated-at="item.updatedAt"
              :meta="itemMeta(item)"
              :members="itemMembers(item)"
              :icon-class="cardIconClass(item)"
              :icon-label="cardIconLabel(item)"
              :can-manage="canManage(item)"
              :pinned="item.pinned"
              :sheet-actions="item.kind === 'learning_sheet'"
              :clip-actions="item.kind === 'conversation_clip'"
              :course-actions="item.kind === 'course_resource'"
              :design-actions="item.kind === 'teaching_design'"
              :diagram-type="item.diagramType"
              :show-copy="canCopyDiagram(item)"
              :folders="item.kind === 'conversation' ? conversationFolderOptions : []"
              :filed="conversationFiled(item)"
              @open="openItem(item)"
              @command="(command: string) => onCardCommand(item, command)"
            >
              <template
                v-if="item.kind === 'diagram'"
                #actions
              >
                <LibraryDiagramCardMenu
                  v-for="diagram in diagramMenuList(item)"
                  :key="diagram.id"
                  :diagram="diagram"
                  :folders="diagramFolders"
                  :show-archive="true"
                  :show-unfile="Boolean(diagram.folder_id)"
                  @command="(command: string) => onCardCommand(item, command)"
                />
              </template>
            </MyLibraryResourceCard>
          </div>
          <MyLibraryScrollSentinel
            v-if="mixedHasMore"
            :stamp="visibleMixedResources.length"
            @visible="revealMixed"
          />
        </template>
      </template>
      <template v-else-if="filter === 'seminar'">
        <p
          v-if="seminarsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.seminarLoadFailed" />
        </p>
        <p
          v-if="seminarsLoading && seminarItems.length === 0"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="!hasVisible && !seminarsLoadFailed"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.empty" />
        </p>
        <p
          v-else-if="searchPending"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="isSearching && !hasVisible"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.searchEmpty" />
        </p>

        <section
          v-for="group in visibleGroups"
          v-else-if="!isSearching || hasVisible"
          :key="group.kind"
          class="my-library-section"
        >
          <h2>
            {{ kindLabel(group.kind) }}
            <span>{{ group.items.length }}</span>
          </h2>
          <p
            v-if="group.items.length === 0 && !seminarsLoadFailed"
            class="my-library-section-empty"
          >
            <I18nText k="sidebar.resource.sectionEmpty" />
          </p>
          <template v-else>
            <MyLibraryListHeader v-if="viewMode === 'list'" />
            <div class="my-library-grid">
              <MyLibraryResourceCard
                v-for="item in visibleSeminarItems"
                :key="`${item.kind}:${item.id}`"
                :kind="item.kind"
                :title="itemTitle(item)"
                :type-label="itemType(item)"
                :updated-at="item.updatedAt"
                :meta="itemMeta(item)"
                :members="itemMembers(item)"
                :icon-class="cardIconClass(item)"
                :icon-label="cardIconLabel(item)"
                :can-manage="canManage(item)"
                :pinned="item.pinned"
                @open="openItem(item)"
                @command="(command: string) => onCardCommand(item, command)"
              />
            </div>
          </template>
          <MyLibraryScrollSentinel
            v-if="seminarHasMore"
            :stamp="visibleSeminarItems.length"
            @visible="revealSeminars"
          />
        </section>
      </template>
    </div>
    <input
      ref="replaceInput"
      class="my-library-replace-file"
      type="file"
      accept=".zip,.html,.htm,application/zip,text/html"
      @change="onReplacePicked"
    />
    <input
      ref="replaceFolderInput"
      class="my-library-replace-file"
      type="file"
      webkitdirectory
      multiple
      @change="onReplaceFolderPicked"
    />
    <LibraryTeachingDesignViewer
      v-if="viewerBlob && viewerDesign"
      :title="viewerTitle"
      :blob="viewerBlob"
      :exporting="exportingDesign"
      @close="closeViewer"
      @failed="onViewerFailed"
      @export-word="exportOpenDesign"
    />
    <LibraryLearningSheetViewer
      v-else-if="viewerBlob"
      :title="viewerTitle"
      :format="viewerFormat"
      :blob="viewerBlob"
      @close="closeViewer"
      @failed="onViewerFailed"
    />
    <LibraryConversationClipViewer
      v-if="clipViewer"
      :clip="clipViewer"
      @close="closeViewer"
    />
    <MyLibraryCourseShareDialog
      v-model="shareOpen"
      :course="shareCourse"
      @saved="upsertCourse"
    />
  </div>
</template>

<style scoped src="./MyResourceLibraryPage.scoped.css"></style>

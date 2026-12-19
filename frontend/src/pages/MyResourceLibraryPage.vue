<script setup lang="ts">
/**
 * Personal library. All mixes every resource by time.
 * Category tabs keep chats, seminars, and diagrams in their own panes.
 */
import { ElInput } from 'element-plus'

import { Search } from '@lucide/vue'

import LibraryLearningSheetViewer from '@/components/library/LibraryLearningSheetViewer.vue'
import MyLibraryConversationPane from '@/components/library/MyLibraryConversationPane.vue'
import MyLibraryDiagramPane from '@/components/library/MyLibraryDiagramPane.vue'
import MyLibraryLearningSheetPane from '@/components/library/MyLibraryLearningSheetPane.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import { useMyResourceLibraryPage } from '@/composables/sidebar/useMyResourceLibraryPage'

const {
  t,
  DIAGRAM_SHEET_KINDS,
  SEMINAR_LIBRARY_KINDS,
  filters,
  filter,
  sheetKind,
  seminarKind,
  searchQuery,
  mixedResources,
  visibleGroups,
  isLoading,
  hasAny,
  isSearching,
  hasVisible,
  viewerTitle,
  viewerFormat,
  viewerBlob,
  kindLabel,
  filterLabel,
  sheetKindLabel,
  seminarKindLabel,
  selectFilter,
  itemTitle,
  itemMeta,
  itemMembers,
  cardIconClass,
  cardIconLabel,
  canManage,
  canCopyDiagram,
  onCardCommand,
  openItem,
  closeViewer,
  onViewerFailed,
} = useMyResourceLibraryPage()
</script>

<template>
  <div class="my-library">
    <header class="my-library-head">
      <h1><I18nText k="sidebar.recent.myLibrary" /></h1>
      <p><I18nText k="sidebar.recent.myLibraryLead" /></p>
    </header>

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

    <div class="my-library-body">
      <MyLibraryDiagramPane
        v-if="filter === 'diagram' && sheetKind !== 'learning_sheet'"
        :search-query="searchQuery"
      />
      <MyLibraryLearningSheetPane
        v-if="filter === 'diagram' && sheetKind !== 'canvas'"
        :search-query="searchQuery"
        :show-heading="sheetKind === 'all'"
      />
      <MyLibraryConversationPane
        v-if="filter === 'conversation'"
        :search-query="searchQuery"
      />
      <template v-if="filter === 'all'">
        <p
          v-if="isLoading && !hasAny"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="!hasAny"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.empty" />
        </p>
        <p
          v-else-if="isSearching && !hasVisible"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.searchEmpty" />
        </p>
        <div
          v-else
          class="my-library-grid my-library-grid--all"
        >
          <MyLibraryResourceCard
            v-for="item in mixedResources"
            :key="`${item.kind}:${item.id}`"
            :kind="item.kind"
            :title="itemTitle(item)"
            :meta="itemMeta(item)"
            :members="itemMembers(item)"
            :icon-class="cardIconClass(item)"
            :icon-label="cardIconLabel(item)"
            :can-manage="canManage(item)"
            :pinned="item.pinned"
            :sheet-actions="item.kind === 'learning_sheet'"
            :diagram-type="item.diagramType"
            :show-copy="canCopyDiagram(item)"
            @open="openItem(item)"
            @command="(command: string) => onCardCommand(item, command)"
          />
        </div>
      </template>
      <template v-else-if="filter === 'seminar'">
        <p
          v-if="isLoading && !hasAny"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="!hasAny"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.empty" />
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
            v-if="group.items.length === 0"
            class="my-library-section-empty"
          >
            <I18nText k="sidebar.resource.sectionEmpty" />
          </p>
          <div
            v-else
            class="my-library-grid"
          >
            <MyLibraryResourceCard
              v-for="item in group.items"
              :key="`${item.kind}:${item.id}`"
              :kind="item.kind"
              :title="itemTitle(item)"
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
        </section>
      </template>
    </div>
    <LibraryLearningSheetViewer
      v-if="viewerBlob"
      :title="viewerTitle"
      :format="viewerFormat"
      :blob="viewerBlob"
      @close="closeViewer"
      @failed="onViewerFailed"
    />
  </div>
</template>

<style scoped src="./MyResourceLibraryPage.scoped.css"></style>

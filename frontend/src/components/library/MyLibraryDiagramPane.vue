<script setup lang="ts">
/**
 * Diagram tab of My library: user folders on top, unfiled diagrams below.
 * Each card shows the type preview on the left and the name and date on the right.
 */
import { computed } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import { ChevronLeft, MoreHorizontal, Plus, Upload } from '@lucide/vue'

import I18nTooltip from '@/components/common/I18nTooltip.vue'
import LibraryDiagramCardMenu from '@/components/library/LibraryDiagramCardMenu.vue'
import LibraryFileImportDialog from '@/components/library/LibraryFileImportDialog.vue'
import LibraryFolderCreateDialog from '@/components/library/LibraryFolderCreateDialog.vue'
import LibraryFolderIcon from '@/components/library/LibraryFolderIcon.vue'
import MyLibraryListHeader from '@/components/library/MyLibraryListHeader.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import type { DiagramSheetKind } from '@/composables/sidebar/myResourceLibrary'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { useMyLibraryDiagramPane } from '@/composables/sidebar/useMyLibraryDiagramPane'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'

const props = withDefaults(
  defineProps<{
    searchQuery?: string
    sheetKind?: DiagramSheetKind
  }>(),
  { searchQuery: '', sheetKind: 'all' }
)

const {
  t,
  savedDiagramsStore,
  enteredFolderId,
  createDialogOpen,
  importDialogOpen,
  styleDialogOpen,
  editingFolderId,
  editingName,
  dropFolderId,
  folders,
  styleFolder,
  enteredFolder,
  allFolders,
  unfiled,
  savedCountLabel,
  hasContent,
  bindNameInput,
  diagramsFor,
  itemMeta,
  openDiagram,
  enterFolder,
  leaveFolder,
  onFolderCommand,
  createFolder,
  onCreateFolder,
  onChangeFolderStyle,
  onDiagramDragStart,
  onItemDragEnd,
  onFolderDragOver,
  onFolderDragLeave,
  onFolderDrop,
  openDiagramCard,
  commitFolderName,
  cancelFolderName,
  onDiagramCommand,
} = useMyLibraryDiagramPane(
  () => props.searchQuery,
  () => props.sheetKind
)

const isListView = useMyLibraryListView()
const folderDiagrams = computed(() =>
  enteredFolder.value ? diagramsFor(enteredFolder.value.id) : []
)
const {
  visibleItems: visibleFolderDiagrams,
  hasMoreVisible: folderHasMore,
  revealMore: revealFolderDiagrams,
} = useLibraryVisibleWindow(
  () => folderDiagrams.value,
  () => `${enteredFolderId.value ?? ''}:${props.searchQuery}:${props.sheetKind}`
)
const {
  visibleItems: visibleUnfiled,
  hasMoreVisible: unfiledHasMore,
  revealMore: revealUnfiled,
} = useLibraryVisibleWindow(
  () => unfiled.value,
  () => `${props.searchQuery}:${props.sheetKind}`
)
const searchPending = computed(
  () => Boolean(props.searchQuery.trim()) && savedDiagramsStore.isLoading
)
</script>

<template>
  <div
    class="diagram-pane"
    :class="{ 'is-list': isListView }"
  >
    <p
      v-if="savedDiagramsStore.error"
      class="diagram-pane-empty"
    >
      <I18nText k="sidebar.diagramHistory.loadFailed" />
    </p>
    <p
      v-if="savedDiagramsStore.foldersLoadFailed"
      class="diagram-pane-empty"
    >
      <I18nText k="sidebar.diagramHistory.foldersLoadFailed" />
    </p>
    <p
      v-if="savedDiagramsStore.isLoading && !hasContent"
      class="diagram-pane-empty"
    >
      <I18nText k="common.loading" />
    </p>
    <section
      v-else-if="enteredFolder"
      class="diagram-pane-block"
    >
      <div class="diagram-pane-head">
        <button
          type="button"
          class="diagram-folder-back"
          @click="leaveFolder"
        >
          <ChevronLeft :size="16" />
          {{ enteredFolder.name }}
        </button>
        <div class="diagram-pane-head-actions">
          <I18nTooltip
            v-if="savedDiagramsStore.hasSaveLimit"
            k="sidebar.diagramHistory.trialSaveLimitHint"
            :params="{ n: savedDiagramsStore.maxDiagrams }"
          >
            <span class="diagram-pane-quota">
              <I18nText
                k="sidebar.diagramHistory.savedCount"
                :params="{ count: savedCountLabel }"
              />
            </span>
          </I18nTooltip>
          <button
            type="button"
            class="diagram-pane-import"
            @click="importDialogOpen = true"
          >
            <Upload :size="14" />
            <I18nText k="sidebar.libraryImport.button" />
          </button>
        </div>
      </div>
      <p
        v-if="searchPending"
        class="diagram-pane-empty"
      >
        <I18nText k="common.loading" />
      </p>
      <p
        v-else-if="diagramsFor(enteredFolder.id).length === 0"
        class="diagram-pane-empty"
      >
        <I18nText
          v-if="props.searchQuery.trim()"
          k="sidebar.resource.searchEmpty"
        /><I18nText
          v-else
          k="sidebar.diagramHistory.folderEmpty"
        />
      </p>
      <div
        v-else
        class="diagram-pane-list"
      >
        <MyLibraryListHeader v-if="isListView" />
        <MyLibraryResourceCard
          v-for="diagram in visibleFolderDiagrams"
          :key="diagram.id"
          kind="diagram"
          :title="diagram.title || t('sidebar.history.untitled')"
          :updated-at="Date.parse(diagram.updated_at) || 0"
          :meta="itemMeta(diagram)"
          members=""
          icon-class="is-diagram"
          icon-label=""
          :can-manage="true"
          :pinned="diagram.is_pinned"
          :diagram-type="diagram.diagram_type"
          @open="openDiagram(diagram)"
        >
          <template #actions>
            <LibraryDiagramCardMenu
              :diagram="diagram"
              :folders="allFolders"
              show-archive
              show-unfile
              @command="(command: string) => onDiagramCommand(diagram, command)"
            />
          </template>
        </MyLibraryResourceCard>
        <MyLibraryScrollSentinel
          v-if="folderHasMore"
          :stamp="visibleFolderDiagrams.length"
          @visible="revealFolderDiagrams"
        />
      </div>
    </section>

    <template v-else-if="!savedDiagramsStore.isLoading || hasContent">
      <section class="diagram-pane-block">
        <div class="diagram-pane-head">
          <h2><I18nText k="sidebar.diagramHistory.foldersSection" /></h2>
          <button
            type="button"
            class="diagram-pane-import"
            @click="importDialogOpen = true"
          >
            <Upload :size="14" />
            <I18nText k="sidebar.libraryImport.button" />
          </button>
        </div>
        <div class="diagram-pane-folders">
          <div
            v-for="folder in folders"
            :key="folder.id"
            class="diagram-folder-card"
            :class="{ 'is-drop-target': dropFolderId === folder.id }"
            @dragover="onFolderDragOver(folder.id, $event)"
            @dragleave="onFolderDragLeave(folder.id, $event)"
            @drop.prevent="onFolderDrop(folder.id)"
          >
            <LibraryFolderIcon
              :folder-style="folder.style"
              @open="enterFolder(folder.id)"
            />
            <div class="diagram-folder-caption">
              <input
                v-if="editingFolderId === folder.id"
                :ref="bindNameInput"
                v-model="editingName"
                class="diagram-folder-name-input"
                maxlength="100"
                :aria-label="t('sidebar.diagramHistory.folderNameEdit')"
                @click.stop
                @keydown.enter.prevent="commitFolderName(folder.id, folder.name)"
                @keydown.escape.prevent="cancelFolderName"
                @blur="commitFolderName(folder.id, folder.name)"
              />
              <span
                v-else
                class="diagram-folder-name"
              >
                {{ folder.name }}
              </span>
              <ElDropdown
                trigger="click"
                @command="(command: string) => onFolderCommand(folder.id, folder.name, command)"
              >
                <button
                  type="button"
                  class="diagram-folder-more"
                  :aria-label="t('sidebar.diagramHistory.folderActions')"
                  @click.stop
                >
                  <MoreHorizontal :size="16" />
                </button>
                <template #dropdown>
                  <ElDropdownMenu>
                    <ElDropdownItem command="rename">
                      <I18nText k="sidebar.actions.rename" />
                    </ElDropdownItem>
                    <ElDropdownItem command="style">
                      <I18nText k="sidebar.diagramHistory.folderChangeStyle" />
                    </ElDropdownItem>
                    <ElDropdownItem command="delete">
                      <I18nText k="sidebar.actions.delete" />
                    </ElDropdownItem>
                  </ElDropdownMenu>
                </template>
              </ElDropdown>
            </div>
          </div>
          <button
            type="button"
            class="diagram-folder-create"
            :aria-label="t('sidebar.diagramHistory.folderCreateTitle')"
            @click="createFolder"
          >
            <Plus :size="28" />
          </button>
        </div>
      </section>

      <section class="diagram-pane-block">
        <h2>
          <I18nText k="sidebar.diagramHistory.uncategorizedSection" />
          <I18nTooltip
            v-if="savedDiagramsStore.hasSaveLimit"
            k="sidebar.diagramHistory.trialSaveLimitHint"
            :params="{ n: savedDiagramsStore.maxDiagrams }"
          >
            <span class="diagram-pane-quota">
              <I18nText
                k="sidebar.diagramHistory.savedCount"
                :params="{ count: savedCountLabel }"
              />
            </span>
          </I18nTooltip>
        </h2>
        <p
          v-if="searchPending"
          class="diagram-pane-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="unfiled.length === 0"
          class="diagram-pane-empty"
        >
          <I18nText
            v-if="props.searchQuery.trim()"
            k="sidebar.resource.searchEmpty"
          /><I18nText
            v-else
            k="sidebar.diagramHistory.uncategorizedEmpty"
          />
        </p>
        <div
          v-else
          class="diagram-pane-list"
        >
          <MyLibraryListHeader v-if="isListView" />
          <MyLibraryResourceCard
            v-for="diagram in visibleUnfiled"
            :key="diagram.id"
            kind="diagram"
            :title="diagram.title || t('sidebar.history.untitled')"
            :updated-at="Date.parse(diagram.updated_at) || 0"
            :meta="itemMeta(diagram)"
            members=""
            icon-class="is-diagram"
            icon-label=""
            :can-manage="true"
            :pinned="diagram.is_pinned"
            :diagram-type="diagram.diagram_type"
            draggable
            @dragstart="onDiagramDragStart(diagram, $event)"
            @dragend="onItemDragEnd"
            @open="openDiagramCard(diagram)"
          >
            <template #actions>
              <LibraryDiagramCardMenu
                :diagram="diagram"
                :folders="allFolders"
                show-archive
                @command="(command: string) => onDiagramCommand(diagram, command)"
              />
            </template>
          </MyLibraryResourceCard>
          <MyLibraryScrollSentinel
            v-if="unfiledHasMore"
            :stamp="visibleUnfiled.length"
            @visible="revealUnfiled"
          />
        </div>
      </section>
    </template>
    <LibraryFileImportDialog
      v-model="importDialogOpen"
      :folder-id="enteredFolderId"
    />
    <LibraryFolderCreateDialog
      v-model="createDialogOpen"
      @confirm="onCreateFolder"
    />
    <LibraryFolderCreateDialog
      v-model="styleDialogOpen"
      mode="style"
      :initial-style="styleFolder?.style"
      @confirm="onChangeFolderStyle"
    />
  </div>
</template>

<style scoped src="./MyLibraryDiagramPane.scoped.css"></style>
<style src="./MyLibraryDiagramPane.css"></style>

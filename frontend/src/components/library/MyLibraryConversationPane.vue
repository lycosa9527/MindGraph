<script setup lang="ts">
/**
 * Conversation section of My library: folders on top, unfiled chats below.
 * Folder tiles follow the diagram library.
 */
import { computed } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import { ChevronLeft, MoreHorizontal, Plus } from '@lucide/vue'

import LibraryFolderCreateDialog from '@/components/library/LibraryFolderCreateDialog.vue'
import LibraryFolderIcon from '@/components/library/LibraryFolderIcon.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { useMyLibraryConversationPane } from '@/composables/sidebar/useMyLibraryConversationPane'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'

const FOLDER_OVERLAY_LABEL = 'MindMate'
const FOLDER_OVERLAY_BRAND = ''

const props = withDefaults(
  defineProps<{
    searchQuery?: string
  }>(),
  { searchQuery: '' }
)

const {
  t,
  createDialogOpen,
  styleDialogOpen,
  editingFolderId,
  editingName,
  dropFolderId,
  folders,
  visibleFolders,
  enteredFolder,
  styleFolder,
  unfiled,
  isLoading,
  catalogComplete,
  hasContent,
  conversationsLoadFailed,
  foldersLoadFailed,
  bindNameInput,
  conversationsFor,
  conversationTitle,
  itemMeta,
  openConversation,
  enterFolder,
  leaveFolder,
  createConversationFolder,
  onCreateFolder,
  onChangeFolderStyle,
  commitFolderName,
  cancelFolderName,
  onFolderCommand,
  onCardCommand,
  onConversationDragStart,
  onItemDragEnd,
  onFolderDragOver,
  onFolderDragLeave,
  onFolderDrop,
} = useMyLibraryConversationPane(() => props.searchQuery)

const isListView = useMyLibraryListView()
const folderIconSize = computed(() => (isListView.value ? 36 : 120))
const folderConversations = computed(() =>
  enteredFolder.value ? conversationsFor(enteredFolder.value.id) : []
)
const {
  visibleItems: visibleFolderConversations,
  hasMoreVisible: folderHasMore,
  revealMore: revealFolderConversations,
} = useLibraryVisibleWindow(
  () => folderConversations.value,
  () => `${enteredFolder.value?.id ?? ''}:${props.searchQuery}`
)
const {
  visibleItems: visibleUnfiled,
  hasMoreVisible: unfiledHasMore,
  revealMore: revealUnfiled,
} = useLibraryVisibleWindow(
  () => unfiled.value,
  () => props.searchQuery
)
const searchPending = computed(() => Boolean(props.searchQuery.trim()) && !catalogComplete.value)
</script>

<template>
  <div
    class="conversation-pane"
    :class="{ 'is-list': isListView }"
  >
    <p
      v-if="conversationsLoadFailed"
      class="conversation-pane-empty"
    >
      <I18nText k="sidebar.chatHistory.loadFailed" />
    </p>
    <p
      v-if="foldersLoadFailed"
      class="conversation-pane-empty"
    >
      <I18nText k="sidebar.chatHistory.foldersLoadFailed" />
    </p>
    <p
      v-if="isLoading && !hasContent"
      class="conversation-pane-empty"
    >
      <I18nText k="common.loading" />
    </p>
    <section
      v-else-if="enteredFolder"
      class="conversation-pane-block"
    >
      <button
        type="button"
        class="conversation-folder-back"
        @click="leaveFolder"
      >
        <ChevronLeft :size="16" />
        {{ enteredFolder.name }}
      </button>
      <p
        v-if="searchPending"
        class="conversation-pane-empty"
      >
        <I18nText k="common.loading" />
      </p>
      <p
        v-else-if="conversationsFor(enteredFolder.id).length === 0"
        class="conversation-pane-empty"
      >
        <I18nText
          v-if="props.searchQuery.trim()"
          k="sidebar.resource.searchEmpty"
        /><I18nText
          v-else
          k="sidebar.chatHistory.folderEmpty"
        />
      </p>
      <div
        v-else
        class="conversation-pane-list"
      >
        <MyLibraryResourceCard
          v-for="conversation in visibleFolderConversations"
          :key="conversation.id"
          kind="conversation"
          :title="conversationTitle(conversation)"
          :meta="itemMeta(conversation)"
          members=""
          icon-class="is-conversation"
          icon-label=""
          :can-manage="true"
          :pinned="Boolean(conversation.is_pinned)"
          :folders="folders"
          filed
          @open="openConversation(conversation)"
          @command="(command: string) => onCardCommand(conversation, command)"
        />
        <MyLibraryScrollSentinel
          v-if="folderHasMore"
          :stamp="visibleFolderConversations.length"
          @visible="revealFolderConversations"
        />
      </div>
    </section>

    <template v-else-if="!isLoading || hasContent">
      <section class="conversation-pane-block">
        <h2><I18nText k="sidebar.chatHistory.foldersSection" /></h2>
        <div class="conversation-pane-folders">
          <div
            v-for="folder in visibleFolders"
            :key="folder.id"
            class="conversation-folder-card"
            :class="{ 'is-drop-target': dropFolderId === folder.id }"
            @dragover="onFolderDragOver(folder.id, $event)"
            @dragleave="onFolderDragLeave(folder.id, $event)"
            @drop.prevent="onFolderDrop(folder.id)"
          >
            <LibraryFolderIcon
              :folder-style="folder.style"
              artwork="conversation"
              :size="folderIconSize"
              :label="FOLDER_OVERLAY_LABEL"
              :brand="FOLDER_OVERLAY_BRAND"
              @open="enterFolder(folder.id)"
            />
            <div class="conversation-folder-caption">
              <input
                v-if="editingFolderId === folder.id"
                :ref="bindNameInput"
                v-model="editingName"
                class="conversation-folder-name-input"
                maxlength="100"
                :aria-label="t('sidebar.diagramHistory.folderNameEdit')"
                @click.stop
                @keydown.enter.prevent="commitFolderName(folder.id, folder.name)"
                @keydown.escape.prevent="cancelFolderName"
                @blur="commitFolderName(folder.id, folder.name)"
              />
              <span
                v-else
                class="conversation-folder-name"
              >
                {{ folder.name }}
              </span>
              <ElDropdown
                trigger="click"
                @command="(command: string) => onFolderCommand(folder.id, folder.name, command)"
              >
                <button
                  type="button"
                  class="conversation-folder-more"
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
            class="conversation-folder-create"
            :aria-label="t('sidebar.chatHistory.folderCreateTitle')"
            @click="createConversationFolder"
          >
            <Plus :size="28" />
          </button>
        </div>
      </section>

      <section class="conversation-pane-block">
        <h2>
          <I18nText k="sidebar.resource.conversation" />
          <span>{{ unfiled.length }}</span>
        </h2>
        <p
          v-if="searchPending"
          class="conversation-pane-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="unfiled.length === 0"
          class="conversation-pane-empty"
        >
          <I18nText
            v-if="props.searchQuery.trim()"
            k="sidebar.resource.searchEmpty"
          /><I18nText
            v-else
            k="sidebar.chatHistory.uncategorizedEmpty"
          />
        </p>
        <div
          v-else
          class="conversation-pane-list"
        >
          <MyLibraryResourceCard
            v-for="conversation in visibleUnfiled"
            :key="conversation.id"
            kind="conversation"
            :title="conversationTitle(conversation)"
            :meta="itemMeta(conversation)"
            members=""
            icon-class="is-conversation"
            icon-label=""
            :can-manage="true"
            :pinned="Boolean(conversation.is_pinned)"
            :folders="folders"
            :draggable="folders.length > 0"
            @open="openConversation(conversation)"
            @command="(command: string) => onCardCommand(conversation, command)"
            @dragstart="(event: DragEvent) => onConversationDragStart(conversation, event)"
            @dragend="onItemDragEnd"
          />
          <MyLibraryScrollSentinel
            v-if="unfiledHasMore"
            :stamp="visibleUnfiled.length"
            @visible="revealUnfiled"
          />
        </div>
      </section>
    </template>
    <LibraryFolderCreateDialog
      v-model="createDialogOpen"
      artwork="conversation"
      :overlay-label="FOLDER_OVERLAY_LABEL"
      :overlay-brand="FOLDER_OVERLAY_BRAND"
      @confirm="onCreateFolder"
    />
    <LibraryFolderCreateDialog
      v-model="styleDialogOpen"
      mode="style"
      artwork="conversation"
      :initial-style="styleFolder?.style"
      :overlay-label="FOLDER_OVERLAY_LABEL"
      :overlay-brand="FOLDER_OVERLAY_BRAND"
      @confirm="onChangeFolderStyle"
    />
  </div>
</template>

<style scoped src="./MyLibraryConversationPane.scoped.css"></style>

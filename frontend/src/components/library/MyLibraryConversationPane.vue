<script setup lang="ts">
/**
 * Conversation section of My library: folders on top, unfiled chats below.
 * Folder tiles follow the diagram library.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu, ElMessageBox } from 'element-plus'

import { ChevronLeft, MoreHorizontal, Plus } from '@lucide/vue'

import LibraryFolderCreateDialog from '@/components/library/LibraryFolderCreateDialog.vue'
import LibraryFolderIcon from '@/components/library/LibraryFolderIcon.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import {
  useDeleteConversation,
  usePinConversation,
  useRenameConversation,
} from '@/composables/queries/useDifyMutations'
import {
  useCreateMindmateFolder,
  useDeleteMindmateFolder,
  useMindmateFolders,
  useMoveMindmateConversation,
  useRenameMindmateFolder,
  useUpdateMindmateFolderStyle,
} from '@/composables/queries/useMindmateFolderQueries'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useLibraryFolderDrag } from '@/composables/sidebar/useLibraryFolderDrag'
import { conversationsInFolder } from '@/composables/sidebar/useMindmateArchiveHistory'
import { useMindMateStore } from '@/stores'
import type { LibraryFolderStyle } from '@/utils/libraryFolderStyle'
import { openLibraryConversation } from '@/utils/mindmateSeminarLibrarySave'

const FOLDER_OVERLAY_LABEL = 'MindMate'
const FOLDER_OVERLAY_BRAND = ''

interface LibraryConversation {
  id: string
  name: string
  updated_at: number
  is_pinned?: boolean
  folder_id?: string | null
  dify_user?: string
  server?: number
  mindbot_config_id?: number | null
}

const props = withDefaults(
  defineProps<{
    searchQuery?: string
  }>(),
  { searchQuery: '' }
)

const { t } = useLanguage()
const notify = useNotifications()
const mindMateStore = useMindMateStore()
const { data: conversationsData } = useConversations()
const { data: pinnedData } = usePinnedConversations()
const { data: folderData } = useMindmateFolders()
const { mutate: pinConversation } = usePinConversation()
const { mutate: renameConversation } = useRenameConversation()
const { mutate: deleteConversation } = useDeleteConversation()
const { mutateAsync: createFolder } = useCreateMindmateFolder()
const { mutateAsync: renameFolder } = useRenameMindmateFolder()
const { mutateAsync: updateFolderStyle } = useUpdateMindmateFolderStyle()
const { mutateAsync: deleteFolder } = useDeleteMindmateFolder()
const { mutateAsync: moveConversation } = useMoveMindmateConversation()

const enteredFolderId = ref<string | null>(null)
const createDialogOpen = ref(false)
const styleDialogOpen = ref(false)
const styleFolderId = ref<string | null>(null)
const editingFolderId = ref<string | null>(null)
const editingName = ref('')
const nameInputEl = ref<HTMLInputElement | null>(null)
const {
  dropFolderId,
  dragMoved,
  onItemDragStart,
  onItemDragEnd,
  onFolderDragOver,
  onFolderDragLeave,
  onFolderDrop,
} = useLibraryFolderDrag(async (conversationId, folderId) => {
  const conversation = conversations.value.find((item) => item.id === conversationId)
  if (!conversation) {
    return
  }
  await moveToFolder(conversation, folderId)
})

const folders = computed(() => folderData.value?.folders ?? [])
const folderIds = computed(() => new Set(folders.value.map((folder) => folder.id)))
const conversations = computed((): LibraryConversation[] => {
  const pinnedIds = pinnedData.value?.ids
  const folderByConversation = new Map(
    (folderData.value?.assignments ?? []).map((row) => [row.conversation_id, row.folder_id])
  )
  return (conversationsData.value ?? []).map((conversation) => ({
    ...conversation,
    is_pinned:
      Boolean(conversation.is_pinned) ||
      (pinnedIds instanceof Set && pinnedIds.has(conversation.id)),
    folder_id: folderByConversation.get(conversation.id) ?? null,
  }))
})

const enteredFolder = computed(
  () => folders.value.find((folder) => folder.id === enteredFolderId.value) ?? null
)
const styleFolder = computed(
  () => folders.value.find((folder) => folder.id === styleFolderId.value) ?? null
)

watch(enteredFolder, (folder) => {
  if (enteredFolderId.value && !folder) {
    enteredFolderId.value = null
  }
})

function bindNameInput(el: unknown): void {
  nameInputEl.value = el instanceof HTMLInputElement ? el : null
}

function conversationTitle(conversation: LibraryConversation): string {
  return conversation.name.trim() || t('sidebar.history.untitled')
}

function conversationVisible(conversation: LibraryConversation): boolean {
  const folder = folders.value.find((item) => item.id === conversation.folder_id)
  return matchesSearchQuery(
    [conversationTitle(conversation), t('sidebar.resource.conversation'), folder?.name ?? ''].join(
      ' '
    ),
    props.searchQuery
  )
}

const visibleFolders = computed(() => {
  const query = props.searchQuery.trim()
  if (!query) {
    return folders.value
  }
  return folders.value.filter((folder) => {
    if (matchesSearchQuery(folder.name, query)) {
      return true
    }
    return conversations.value.some(
      (conversation) => conversation.folder_id === folder.id && conversationVisible(conversation)
    )
  })
})

function byRecent(a: LibraryConversation, b: LibraryConversation): number {
  if (Boolean(a.is_pinned) !== Boolean(b.is_pinned)) {
    return a.is_pinned ? -1 : 1
  }
  return b.updated_at - a.updated_at
}

const unfiled = computed(() =>
  conversations.value
    .filter(
      (conversation) => !conversation.folder_id || !folderIds.value.has(conversation.folder_id)
    )
    .filter((conversation) => conversationVisible(conversation))
    .sort(byRecent)
)

function conversationsFor(folderId: string): LibraryConversation[] {
  return conversationsInFolder(conversations.value, folderId).filter((conversation) =>
    conversationVisible(conversation)
  )
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function formatStamp(seconds: number): string {
  if (!seconds) {
    return ''
  }
  const date = new Date(seconds * 1000)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function itemMeta(conversation: LibraryConversation): string {
  const time = formatStamp(conversation.updated_at)
  const label = t('sidebar.resource.conversation')
  return time ? `${label} | ${time}` : label
}

function conversationRoute(conversation: LibraryConversation): {
  difyUser?: string
  server?: number
  mindbotConfigId?: number | null
} {
  return {
    difyUser: conversation.dify_user,
    server: conversation.server,
    mindbotConfigId: conversation.mindbot_config_id,
  }
}

function openConversation(conversation: LibraryConversation): void {
  if (dragMoved.value) {
    return
  }
  openLibraryConversation(conversation.id, conversation.name)
}

function enterFolder(folderId: string): void {
  enteredFolderId.value = folderId
}

function leaveFolder(): void {
  enteredFolderId.value = null
}

function createConversationFolder(): void {
  createDialogOpen.value = true
}

async function onCreateFolder(payload: { name: string; style: LibraryFolderStyle }): Promise<void> {
  try {
    await createFolder({ name: payload.name, style: payload.style })
    notify.successKey('sidebar.chatHistory.folderCreated')
  } catch {
    notify.errorKey('sidebar.chatHistory.folderCreateFailed')
  }
}

async function onChangeFolderStyle(payload: {
  name: string
  style: LibraryFolderStyle
}): Promise<void> {
  const folderId = styleFolderId.value
  styleFolderId.value = null
  if (!folderId) {
    return
  }
  const current = folders.value.find((folder) => folder.id === folderId)
  if (!current || current.style === payload.style) {
    return
  }
  try {
    await updateFolderStyle({ folderId, style: payload.style })
    notify.successKey('sidebar.diagramHistory.folderStyleUpdated')
  } catch {
    notify.errorKey('sidebar.diagramHistory.folderStyleUpdateFailed')
  }
}

function startRenameFolder(folderId: string, currentName: string): void {
  editingFolderId.value = folderId
  editingName.value = currentName
  void nextTick(() => {
    nameInputEl.value?.focus()
    nameInputEl.value?.select()
  })
}

function cancelFolderName(): void {
  editingFolderId.value = null
  editingName.value = ''
}

async function commitFolderName(folderId: string, currentName: string): Promise<void> {
  if (editingFolderId.value !== folderId) {
    return
  }
  const name = editingName.value.trim()
  editingFolderId.value = null
  editingName.value = ''
  if (!name || name === currentName) {
    return
  }
  try {
    await renameFolder({ folderId, name })
    notify.successKey('sidebar.chatHistory.folderRenamed')
  } catch {
    notify.errorKey('sidebar.chatHistory.folderRenameFailed')
  }
}

async function removeFolder(folderId: string): Promise<void> {
  try {
    await ElMessageBox.confirm(
      t('sidebar.chatHistory.folderDeleteConfirm'),
      t('sidebar.chatHistory.folderDeleteTitle'),
      {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  try {
    await deleteFolder(folderId)
    if (enteredFolderId.value === folderId) {
      enteredFolderId.value = null
    }
    notify.successKey('sidebar.chatHistory.folderDeleted')
  } catch {
    notify.errorKey('sidebar.chatHistory.folderDeleteFailed')
  }
}

function onFolderCommand(folderId: string, folderName: string, command: string): void {
  if (command === 'rename') {
    startRenameFolder(folderId, folderName)
    return
  }
  if (command === 'style') {
    styleFolderId.value = folderId
    styleDialogOpen.value = true
    return
  }
  if (command === 'delete') {
    void removeFolder(folderId)
  }
}

async function moveToFolder(
  conversation: LibraryConversation,
  folderId: string | null
): Promise<void> {
  try {
    await moveConversation({ conversationId: conversation.id, folderId })
    notify.successKey(
      folderId ? 'sidebar.chatHistory.movedToFolder' : 'sidebar.chatHistory.removedFromFolder'
    )
  } catch {
    notify.errorKey('sidebar.chatHistory.moveFailed')
  }
}

async function renameChat(conversation: LibraryConversation): Promise<void> {
  const currentName = conversation.name.trim()
  const name = await promptLibraryName(
    t,
    t('sidebar.actions.rename'),
    t('sidebar.diagramHistory.renamePrompt'),
    currentName
  )
  if (!name || name === currentName) {
    return
  }
  mindMateStore.renameConversation(conversation.id, name)
  renameConversation({ convId: conversation.id, name, ...conversationRoute(conversation) })
}

async function deleteChat(conversation: LibraryConversation): Promise<void> {
  try {
    await ElMessageBox.confirm(conversationTitle(conversation), t('sidebar.actions.delete'), {
      confirmButtonText: t('common.delete'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
    })
  } catch {
    return
  }
  mindMateStore.deleteConversation(conversation.id)
  deleteConversation({ convId: conversation.id, ...conversationRoute(conversation) })
}

function onCardCommand(conversation: LibraryConversation, command: string): void {
  if (command === 'pin') {
    pinConversation({ convId: conversation.id, ...conversationRoute(conversation) })
    return
  }
  if (command === 'rename') {
    void renameChat(conversation)
    return
  }
  if (command === 'delete') {
    void deleteChat(conversation)
    return
  }
  if (command === 'unfile') {
    void moveToFolder(conversation, null)
    return
  }
  if (command.startsWith('folder:')) {
    void moveToFolder(conversation, command.slice(7))
  }
}

function onConversationDragStart(conversation: LibraryConversation, event: DragEvent): void {
  onItemDragStart(conversation.id, event)
}
</script>

<template>
  <div class="conversation-pane">
    <section
      v-if="enteredFolder"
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
        v-if="conversationsFor(enteredFolder.id).length === 0"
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
          v-for="conversation in conversationsFor(enteredFolder.id)"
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
      </div>
    </section>

    <template v-else>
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
          v-if="unfiled.length === 0"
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
            v-for="conversation in unfiled"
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

/**
 * Conversation tab of My library: user folders on top, unfiled chats below.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElMessageBox } from 'element-plus'

import { useQueryClient } from '@tanstack/vue-query'

import { useLanguage, useNotifications } from '@/composables'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import { difyKeys } from '@/composables/queries/difyKeys'
import {
  useDeleteConversation,
  usePinConversation,
  useRenameConversation,
} from '@/composables/queries/useDifyMutations'
import { removeLibraryConversation } from '@/composables/queries/useLibraryConversationQueries'
import {
  useCreateMindmateFolder,
  useDeleteMindmateFolder,
  useMindmateFolders,
  useMoveMindmateConversation,
  useRenameMindmateFolder,
  useUpdateMindmateFolderStyle,
} from '@/composables/queries/useMindmateFolderQueries'
import {
  patchMyLibraryViewState,
  readMyLibraryViewState,
} from '@/composables/sidebar/myLibraryViewState'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useLibraryConversationMembership } from '@/composables/sidebar/useLibraryConversationMembership'
import { useLibraryConversationPreview } from '@/composables/sidebar/useLibraryConversationPreview'
import { useLibraryFolderDrag } from '@/composables/sidebar/useLibraryFolderDrag'
import { conversationsInFolder } from '@/composables/sidebar/useMindmateArchiveHistory'
import { useMindMateStore } from '@/stores'
import type { LibraryFolderStyle } from '@/utils/libraryFolderStyle'
import { openLibraryConversation } from '@/utils/mindmateSeminarLibrarySave'

export interface LibraryConversation {
  id: string
  name: string
  updated_at: number
  is_pinned?: boolean
  folder_id?: string | null
  dify_user?: string
  server?: number
  mindbot_config_id?: number | null
}

export function useMyLibraryConversationPane(searchQuery: () => string) {
  const { t } = useLanguage()
  const notify = useNotifications()
  const mindMateStore = useMindMateStore()
  const {
    data: fullConversations,
    isLoading: conversationsLoading,
    isError: conversationsLoadFailed,
  } = useConversations()
  const { preview: previewConversations, ensurePreview } = useLibraryConversationPreview()
  const conversationsData = computed(() => fullConversations.value ?? previewConversations.value)
  const { conversationKeptInLibrary } = useLibraryConversationMembership()
  if (!fullConversations.value) {
    void ensurePreview()
  }
  const { data: pinnedData } = usePinnedConversations()
  const {
    data: folderData,
    isLoading: foldersLoading,
    isError: foldersLoadFailed,
  } = useMindmateFolders()
  const { mutate: pinConversation } = usePinConversation()
  const { mutate: renameConversation } = useRenameConversation()
  const { mutate: deleteConversation } = useDeleteConversation()
  const { mutateAsync: createFolder } = useCreateMindmateFolder()
  const { mutateAsync: renameFolder } = useRenameMindmateFolder()
  const { mutateAsync: updateFolderStyle } = useUpdateMindmateFolderStyle()
  const { mutateAsync: deleteFolder } = useDeleteMindmateFolder()
  const { mutateAsync: moveConversation } = useMoveMindmateConversation()
  const queryClient = useQueryClient()

  const enteredFolderId = ref<string | null>(readMyLibraryViewState().conversationFolderId)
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
    return (conversationsData.value ?? [])
      .filter((conversation) => conversationKeptInLibrary(conversation.id))
      .map((conversation) => ({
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
  const isLoading = computed(
    () =>
      (conversationsLoading.value && (conversationsData.value?.length ?? 0) === 0) ||
      foldersLoading.value
  )
  const catalogComplete = computed(() => !conversationsLoading.value && !foldersLoading.value)
  const hasContent = computed(() => conversations.value.length > 0 || folders.value.length > 0)

  watch(enteredFolder, (folder) => {
    if (enteredFolderId.value && !folder) {
      enteredFolderId.value = null
    }
  })

  watch(enteredFolderId, (folderId) => {
    patchMyLibraryViewState({ conversationFolderId: folderId })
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
      [
        conversationTitle(conversation),
        t('sidebar.resource.conversation'),
        folder?.name ?? '',
      ].join(' '),
      searchQuery()
    )
  }

  const visibleFolders = computed(() => {
    const query = searchQuery().trim()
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
    openLibraryConversation(conversation.id, conversation.name, conversationRoute(conversation))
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

  async function onCreateFolder(payload: {
    name: string
    style: LibraryFolderStyle
  }): Promise<void> {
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
    if (!name) {
      notify.errorKey('sidebar.diagramHistory.nameRequired')
      return
    }
    if (name === currentName) {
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
      t('sidebar.chatHistory.renameTitle'),
      t('sidebar.chatHistory.renamePrompt'),
      currentName
    )
    if (!name || name === currentName) {
      return
    }
    mindMateStore.renameConversation(conversation.id, name)
    renameConversation(
      { convId: conversation.id, name, ...conversationRoute(conversation) },
      {
        onError: () => {
          mindMateStore.renameConversation(conversation.id, currentName)
          notify.errorKey('sidebar.chatHistory.renameFailed')
        },
      }
    )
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
    const snapshot = mindMateStore.conversations.find((row) => row.id === conversation.id)
    mindMateStore.deleteConversation(conversation.id)
    deleteConversation(
      { convId: conversation.id, ...conversationRoute(conversation) },
      {
        onError: () => {
          if (snapshot && !mindMateStore.conversations.some((row) => row.id === snapshot.id)) {
            mindMateStore.conversations.unshift(snapshot)
          }
          notify.errorKey('sidebar.chatHistory.deleteFailed')
        },
      }
    )
  }

  async function removeChatFromLibrary(conversation: LibraryConversation): Promise<void> {
    try {
      await removeLibraryConversation(conversation.id)
      await queryClient.invalidateQueries({ queryKey: difyKeys.libraryConversations() })
      if (conversation.folder_id) {
        try {
          await moveConversation({ conversationId: conversation.id, folderId: null })
        } catch {
          // Membership already dropped; a leftover folder assignment stays hidden.
        }
      }
      notify.successKey('sidebar.recent.removedFromLibrary')
    } catch {
      notify.errorKey('sidebar.recent.removeFromLibraryFailed')
    }
  }

  function onCardCommand(conversation: LibraryConversation, command: string): void {
    if (command === 'pin') {
      pinConversation(
        { convId: conversation.id, ...conversationRoute(conversation) },
        {
          onError: () => {
            notify.errorKey('sidebar.chatHistory.pinFailed')
          },
        }
      )
      return
    }
    if (command === 'rename') {
      void renameChat(conversation)
      return
    }
    if (command === 'remove-library') {
      void removeChatFromLibrary(conversation)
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

  return {
    t,
    enteredFolderId,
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
  }
}

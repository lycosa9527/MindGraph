/**
 * Pin, rename, delete, and live-session actions for sidebar recent history.
 * Folder filing stays in My library.
 */
import type { Ref } from 'vue'
import type { RouteLocationNormalizedLoaded } from 'vue-router'

import { useQueryClient } from '@tanstack/vue-query'

import { useLanguage, useNotifications } from '@/composables'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import {
  useDeleteConversation,
  usePinConversation,
  useRenameConversation,
} from '@/composables/queries'
import { difyKeys } from '@/composables/queries/difyKeys'
import type { DifyConversation } from '@/composables/queries/useDifyQueries'
import {
  removeLibraryConversation,
  saveLibraryConversation,
} from '@/composables/queries/useLibraryConversationQueries'
import { seminarIsLive } from '@/composables/sidebar/librarySeminarPresentation'
import type { LibrarySeminarRow } from '@/composables/sidebar/librarySeminars'
import { promptSwissGlassName } from '@/composables/sidebar/promptSwissGlassName'
import type { RecentHistoryRecord } from '@/composables/sidebar/recentHistory'
import { useTeachingWorkspaceStore } from '@/interactivePages/workspaceSessions'
import { useMindMateStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import { seminarInMyLibrary } from '@/utils/libraryMembership'
import {
  confirmMindmateSeminarLeave,
  confirmMindmateSeminarStop,
} from '@/utils/mindmateSeminarConfirm'
import {
  leaveSavedMindmateSeminar,
  removeFinishedSeminarFromLibrary,
  saveFinishedSeminar,
} from '@/utils/mindmateSeminarLibrarySave'
import {
  requestMindmateSeminarLeave,
  requestMindmateSeminarStop,
  teardownMindmateSeminarClient,
} from '@/utils/mindmateSeminarTeardown'

export function useSidebarRecentHistoryActions(options: {
  seminars: Ref<LibrarySeminarRow[]>
  conversations: Ref<DifyConversation[] | undefined>
  route: RouteLocationNormalizedLoaded
  loadSeminars: () => Promise<void>
  itemTitle: (item: RecentHistoryRecord) => string
}) {
  const { t } = useLanguage()
  const notify = useNotifications()
  const mindMateStore = useMindMateStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const workspace = useTeachingWorkspaceStore()
  const { mutate: pinConversation } = usePinConversation()
  const { mutate: renameConversation } = useRenameConversation()
  const { mutate: deleteConversation } = useDeleteConversation()
  const queryClient = useQueryClient()

  async function saveHistoryItemToLibrary(item: RecentHistoryRecord): Promise<void> {
    if (item.kind === 'task') {
      return
    }
    if (item.kind === 'seminar') {
      const seminar = seminarOf(item)
      if (
        !seminar ||
        seminar.owned === false ||
        seminarIsLive(seminar) ||
        seminarInMyLibrary(seminar)
      ) {
        return
      }
      const outcome = await saveFinishedSeminar(seminar.session_id, { openAfterSave: false })
      if (outcome === 'failed') {
        notify.errorKey('sidebar.recent.saveToLibraryFailed')
        return
      }
      notify.successKey('sidebar.recent.savedToLibrary')
      await options.loadSeminars()
      return
    }
    if (item.kind === 'diagram') {
      const ok = await savedDiagramsStore.saveDiagramToLibrary(item.id)
      if (ok) {
        notify.successKey('sidebar.recent.savedToLibrary')
        return
      }
      notify.errorKey('sidebar.recent.saveToLibraryFailed')
      return
    }
    try {
      await saveLibraryConversation(item.id)
      await queryClient.invalidateQueries({ queryKey: difyKeys.libraryConversations() })
      notify.successKey('sidebar.recent.savedToLibrary')
    } catch {
      notify.errorKey('sidebar.recent.saveToLibraryFailed')
    }
  }

  async function removeHistoryItemFromLibrary(item: RecentHistoryRecord): Promise<void> {
    if (item.kind === 'task') {
      return
    }
    if (item.kind === 'seminar') {
      const seminar = seminarOf(item)
      if (!seminar || seminar.owned === false || seminarIsLive(seminar)) {
        return
      }
      const ok = await removeFinishedSeminarFromLibrary(seminar.session_id)
      if (!ok) {
        notify.errorKey('sidebar.recent.removeFromLibraryFailed')
        return
      }
      options.seminars.value = options.seminars.value.map((row) =>
        row.session_id === item.id ? { ...row, library_saved_at: null } : row
      )
      notify.successKey('sidebar.recent.removedFromLibrary')
      return
    }
    if (item.kind === 'diagram') {
      if (itemIsRecipient(item)) {
        return
      }
      const ok = await savedDiagramsStore.removeDiagramFromLibrary(item.id)
      if (ok) {
        notify.successKey('sidebar.recent.removedFromLibrary')
        return
      }
      notify.errorKey('sidebar.recent.removeFromLibraryFailed')
      return
    }
    try {
      await removeLibraryConversation(item.id)
      await queryClient.invalidateQueries({ queryKey: difyKeys.libraryConversations() })
      notify.successKey('sidebar.recent.removedFromLibrary')
    } catch {
      notify.errorKey('sidebar.recent.removeFromLibraryFailed')
    }
  }

  function seminarOf(item: RecentHistoryRecord): LibrarySeminarRow | undefined {
    if (item.kind !== 'seminar') {
      return undefined
    }
    return options.seminars.value.find((row) => row.session_id === item.id)
  }

  function diagramOf(item: RecentHistoryRecord) {
    if (item.kind !== 'diagram') {
      return undefined
    }
    return savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
  }

  function conversationRoute(id: string): {
    difyUser?: string
    server?: number
    mindbotConfigId?: number | null
  } {
    const conversation = (options.conversations.value ?? []).find((row) => row.id === id)
    return {
      difyUser: conversation?.dify_user,
      server: conversation?.server,
      mindbotConfigId: conversation?.mindbot_config_id,
    }
  }

  function itemIsRecipient(item: RecentHistoryRecord): boolean {
    return diagramOf(item)?.share_role === 'recipient'
  }

  async function renameHistoryItem(item: RecentHistoryRecord): Promise<void> {
    const currentName = item.title.trim()
    const titleKey =
      item.kind === 'diagram'
        ? 'sidebar.diagramHistory.renameTitle'
        : item.kind === 'seminar'
          ? 'mindmate.collabSavedRenameTitle'
          : 'sidebar.chatHistory.renameTitle'
    const promptKey =
      item.kind === 'diagram'
        ? 'sidebar.diagramHistory.renamePrompt'
        : item.kind === 'seminar'
          ? 'mindmate.collabSavedRenamePrompt'
          : 'sidebar.chatHistory.renamePrompt'
    const ribbonKey =
      item.kind === 'diagram'
        ? 'sidebar.diagramHistory.title'
        : item.kind === 'seminar'
          ? 'mindmate.collabSavedLibraryTitle'
          : 'sidebar.chatHistory.title'
    const name = await promptSwissGlassName(t, titleKey, promptKey, ribbonKey, currentName)
    if (!name || name === currentName) {
      return
    }
    if (item.kind === 'diagram') {
      await savedDiagramsStore.updateDiagram(item.id, { title: name })
      return
    }
    if (item.kind === 'seminar') {
      const response = await authFetch(
        `/api/mindmate/seminar/my/library/${encodeURIComponent(item.id)}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: name }),
        }
      )
      if (!response.ok) {
        notify.errorKey('mindmate.collabSavedRenameFailed')
        return
      }
      options.seminars.value = options.seminars.value.map((row) =>
        row.session_id === item.id ? { ...row, title: name } : row
      )
      notify.successKey('mindmate.collabSavedRenamed')
      return
    }
    mindMateStore.renameConversation(item.id, name)
    renameConversation({ convId: item.id, name, ...conversationRoute(item.id) })
  }

  async function pinHistoryItem(item: RecentHistoryRecord): Promise<void> {
    if (item.kind === 'diagram') {
      await savedDiagramsStore.pinDiagram(item.id, !item.pinned)
      return
    }
    if (item.kind === 'seminar') {
      const response = await authFetch(
        `/api/mindmate/seminar/my/library/${encodeURIComponent(item.id)}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ pinned: !item.pinned }),
        }
      )
      if (!response.ok) {
        notify.errorKey('mindmate.collabSavedPinFailed')
        return
      }
      options.seminars.value = options.seminars.value.map((row) =>
        row.session_id === item.id ? { ...row, pinned: !item.pinned } : row
      )
      return
    }
    pinConversation({ convId: item.id, ...conversationRoute(item.id) })
  }

  async function deleteHistoryItem(item: RecentHistoryRecord): Promise<void> {
    const owner = workspace.owner
    const message =
      item.kind === 'conversation'
        ? t('sidebar.chatHistory.deleteConfirm')
        : item.kind === 'seminar'
          ? t('mindmate.collabSavedDeleteConfirm')
          : item.kind === 'task'
            ? t('canvas.web.removeTask', { name: options.itemTitle(item) })
            : options.itemTitle(item)
    const titleKey =
      item.kind === 'conversation'
        ? 'sidebar.chatHistory.deleteTitle'
        : item.kind === 'seminar'
          ? 'mindmate.collabSavedDeleteTitle'
          : 'sidebar.actions.delete'
    try {
      await swissGlassConfirm(message, t(titleKey), {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      })
    } catch {
      return
    }
    if (item.kind === 'diagram') {
      if (itemIsRecipient(item)) {
        const removed = await savedDiagramsStore.removeSharedDiagram(item.id)
        if (removed) {
          notify.successKey('sidebar.share.removed')
        } else {
          notify.errorKey('sidebar.share.removeFailed')
        }
        return
      }
      const ok = await savedDiagramsStore.deleteDiagram(item.id)
      if (ok) {
        notify.successKey('sidebar.diagramHistory.deleted')
      } else {
        notify.errorKey('sidebar.diagramHistory.deleteFailed')
      }
      return
    }
    if (item.kind === 'seminar') {
      const response = await authFetch(
        `/api/mindmate/seminar/my/library/${encodeURIComponent(item.id)}`,
        { method: 'DELETE' }
      )
      if (!response.ok) {
        notify.errorKey('mindmate.collabSavedDeleteFailed')
        return
      }
      options.seminars.value = options.seminars.value.filter((row) => row.session_id !== item.id)
      if (options.route.query.saved_seminar === item.id) {
        leaveSavedMindmateSeminar()
      }
      notify.successKey('mindmate.collabSavedDeleted')
      return
    }
    if (item.kind === 'task') {
      if (owner !== workspace.owner) return
      const result = await workspace.removeConfirmed(item)
      if (result !== 'removed' && result !== 'cancelled') notify.errorKey(result)
      return
    }
    mindMateStore.deleteConversation(item.id)
    deleteConversation({ convId: item.id, ...conversationRoute(item.id) })
  }

  async function stopDiagramCollab(item: RecentHistoryRecord): Promise<void> {
    const ok = await savedDiagramsStore.stopDiagramOnlineCollab(item.id)
    if (ok) {
      notify.successKey('collab.ended')
      return
    }
    notify.errorKey('collab.endFailed')
  }

  async function endLiveSeminar(item: RecentHistoryRecord): Promise<void> {
    const seminar = seminarOf(item)
    if (!seminar) {
      return
    }
    if (!(await confirmMindmateSeminarStop(t))) {
      return
    }
    const ok = await requestMindmateSeminarStop(seminar.session_id)
    if (!ok) {
      notify.errorKey('collab.endFailed')
      return
    }
    if (seminar.code) {
      teardownMindmateSeminarClient(seminar.code, { removeFromHistory: true })
    }
    notify.successKey('mindmate.collabStopped')
    await saveFinishedSeminar(seminar.session_id, { openAfterSave: false })
    await options.loadSeminars()
  }

  async function leaveLiveSeminar(item: RecentHistoryRecord): Promise<void> {
    const seminar = seminarOf(item)
    if (!seminar) {
      return
    }
    if (!(await confirmMindmateSeminarLeave(t))) {
      return
    }
    const ok = await requestMindmateSeminarLeave(seminar.session_id)
    if (!ok) {
      notify.errorKey('mindmate.collabLeaveFailed')
      return
    }
    if (seminar.code) {
      teardownMindmateSeminarClient(seminar.code, { removeFromHistory: true })
    }
    notify.successKey('mindmate.collabLeft')
    await options.loadSeminars()
  }

  function onRowCommand(item: RecentHistoryRecord, command: string): void {
    if (command === 'save-library') {
      void saveHistoryItemToLibrary(item)
      return
    }
    if (command === 'remove-library') {
      void removeHistoryItemFromLibrary(item)
      return
    }
    if (command === 'pin') {
      void pinHistoryItem(item)
      return
    }
    if (command === 'rename') {
      void renameHistoryItem(item)
      return
    }
    if (command === 'delete') {
      void deleteHistoryItem(item)
      return
    }
    if (command === 'stop-collab') {
      void stopDiagramCollab(item)
      return
    }
    if (command === 'end-seminar') {
      void endLiveSeminar(item)
      return
    }
    if (command === 'leave-seminar') {
      void leaveLiveSeminar(item)
    }
  }

  return { itemIsRecipient, onRowCommand, saveHistoryItemToLibrary, removeHistoryItemFromLibrary }
}

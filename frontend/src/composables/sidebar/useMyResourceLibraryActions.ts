/**
 * Open, pin, rename, copy, and delete cards on the My library All and seminar tabs.
 */
import type { Ref } from 'vue'
import { useRouter } from 'vue-router'

import { ElMessageBox } from 'element-plus'

import { useQueryClient } from '@tanstack/vue-query'

import { useLanguage, useNotifications } from '@/composables'
import { difyKeys } from '@/composables/queries/difyKeys'
import {
  useDeleteConversation,
  usePinConversation,
  useRenameConversation,
} from '@/composables/queries/useDifyMutations'
import { removeLibraryConversation } from '@/composables/queries/useLibraryConversationQueries'
import { useMoveMindmateConversation } from '@/composables/queries/useMindmateFolderQueries'
import type { LibrarySeminarRow } from '@/composables/sidebar/librarySeminars'
import type { LibraryResource } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useMyResourceLibraryAssetActions } from '@/composables/sidebar/useMyResourceLibraryAssetActions'
import { useMindMateStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  beginExportSavePrompt,
  canvasExportSuggestedFilename,
  clearPendingExportSave,
} from '@/utils/exportSavePicker'
import {
  downloadSavedDiagram,
  libraryExportErrorKey,
  libraryExportSuccessKey,
} from '@/utils/exportSavedDiagram'
import {
  type LibraryConversationClip,
  notifyMindmateLibraryClipsChanged,
  renameLibraryConversationClip,
} from '@/utils/libraryConversationClips'
import {
  type LibraryCourseResource,
  openLibraryCourseResource,
} from '@/utils/libraryCourseResources'
import { type LibraryLearningSheet } from '@/utils/libraryLearningSheets'
import { type LibraryTeachingDesign } from '@/utils/libraryTeachingDesigns'
import {
  notifyMindmateSeminarLibraryChanged,
  openLibraryConversation,
  openLibraryMindmateSeminar,
  openSavedMindmateSeminar,
  removeFinishedSeminarFromLibrary,
} from '@/utils/mindmateSeminarLibrarySave'
import { notifyCanvasExportDelivered } from '@/utils/notifyCanvasExportDelivered'

interface ConversationRouteSource {
  id: string
  dify_user?: string
  server?: number
  mindbot_config_id?: number | null
}

export function useMyResourceLibraryActions(options: {
  conversationsData: Ref<ConversationRouteSource[] | undefined>
  seminars: Ref<LibrarySeminarRow[]>
  sheets: Ref<LibraryLearningSheet[]>
  clips: Ref<LibraryConversationClip[]>
  itemTitle: (item: LibraryResource) => string
  sheetOf: (item: LibraryResource) => LibraryLearningSheet | undefined
  clipOf: (item: LibraryResource) => LibraryConversationClip | undefined
  courseOf: (item: LibraryResource) => LibraryCourseResource | undefined
  designOf: (item: LibraryResource) => LibraryTeachingDesign | undefined
  canCopyDiagram: (item: LibraryResource) => boolean
  onCourseSaved: (row: LibraryCourseResource) => void
  onCourseDeleted: (resourceId: string) => void
  onDesignSaved: (row: LibraryTeachingDesign) => void
  onDesignDeleted: (designId: string) => void
}) {
  const { t } = useLanguage()
  const notify = useNotifications()
  const router = useRouter()
  const mindMateStore = useMindMateStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { mutate: pinConversation } = usePinConversation()
  const { mutate: renameConversation } = useRenameConversation()
  const { mutate: deleteConversation } = useDeleteConversation()
  const { mutateAsync: moveConversation } = useMoveMindmateConversation()
  const queryClient = useQueryClient()
  const assets = useMyResourceLibraryAssetActions({
    sheets: options.sheets,
    clips: options.clips,
    onCourseSaved: options.onCourseSaved,
    onCourseDeleted: options.onCourseDeleted,
    onDesignSaved: options.onDesignSaved,
    onDesignDeleted: options.onDesignDeleted,
  })

  function conversationRoute(id: string): {
    difyUser?: string
    server?: number
    mindbotConfigId?: number | null
  } {
    const conversation = (options.conversationsData.value ?? []).find((row) => row.id === id)
    return {
      difyUser: conversation?.dify_user,
      server: conversation?.server,
      mindbotConfigId: conversation?.mindbot_config_id,
    }
  }

  async function copyDiagramItem(item: LibraryResource): Promise<void> {
    if (!options.canCopyDiagram(item)) {
      return
    }
    const previousError = savedDiagramsStore.error
    const copied = await savedDiagramsStore.duplicateDiagram(item.id)
    if (copied) {
      notify.successKey('sidebar.diagramHistory.duplicated')
      return
    }
    if (savedDiagramsStore.error && savedDiagramsStore.error !== previousError) {
      return
    }
    notify.errorKey('sidebar.diagramHistory.duplicateFailed')
  }

  function renamePrompt(item: LibraryResource): string {
    if (item.kind === 'conversation' || item.kind === 'conversation_clip') {
      return t('sidebar.chatHistory.renamePrompt')
    }
    if (item.kind === 'seminar') {
      return t('mindmate.collabSavedRenamePrompt')
    }
    return t('sidebar.diagramHistory.renamePrompt')
  }

  function renameTitle(item: LibraryResource): string {
    if (item.kind === 'conversation' || item.kind === 'conversation_clip') {
      return t('sidebar.chatHistory.renameTitle')
    }
    if (item.kind === 'seminar') {
      return t('mindmate.collabSavedRenameTitle')
    }
    return t('sidebar.diagramHistory.renameTitle')
  }

  async function renameItem(item: LibraryResource): Promise<void> {
    if (item.kind === 'diagram') {
      const diagram = savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
      if (diagram?.share_role === 'recipient') {
        return
      }
    }
    const currentName = item.title.trim()
    const name = await promptLibraryName(t, renameTitle(item), renamePrompt(item), currentName)
    if (!name || name === currentName) {
      return
    }
    if (item.kind === 'diagram') {
      const ok = await savedDiagramsStore.updateDiagram(item.id, { title: name })
      if (!ok) {
        notify.errorKey('sidebar.diagramHistory.renameFailed')
      }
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
      notifyMindmateSeminarLibraryChanged({ sessionId: item.id, title: name })
      return
    }
    if (item.kind === 'conversation_clip') {
      const ok = await renameLibraryConversationClip(item.id, name)
      if (!ok) {
        notify.errorKey('sidebar.chatHistory.renameFailed')
        return
      }
      options.clips.value = options.clips.value.map((clip) =>
        clip.id === item.id ? { ...clip, title: name } : clip
      )
      notifyMindmateLibraryClipsChanged()
      return
    }
    mindMateStore.renameConversation(item.id, name)
    renameConversation(
      { convId: item.id, name, ...conversationRoute(item.id) },
      {
        onError: () => {
          mindMateStore.renameConversation(item.id, currentName)
          notify.errorKey('sidebar.chatHistory.renameFailed')
        },
      }
    )
  }

  async function pinItem(item: LibraryResource): Promise<void> {
    if (item.kind === 'diagram') {
      const ok = await savedDiagramsStore.pinDiagram(item.id, !item.pinned)
      if (!ok) {
        notify.errorKey('sidebar.diagramHistory.pinFailed')
      }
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
      notifyMindmateSeminarLibraryChanged({ sessionId: item.id })
      return
    }
    pinConversation(
      { convId: item.id, ...conversationRoute(item.id) },
      {
        onError: () => {
          notify.errorKey('sidebar.chatHistory.pinFailed')
        },
      }
    )
  }

  async function deleteItem(item: LibraryResource): Promise<void> {
    const sheet = options.sheetOf(item)
    if (sheet) {
      await assets.deleteSheet(sheet)
      return
    }
    const diagram =
      item.kind === 'diagram'
        ? savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
        : undefined
    const recipient = diagram?.share_role === 'recipient'
    try {
      await ElMessageBox.confirm(
        options.itemTitle(item),
        recipient ? t('sidebar.actions.removeFromLibrary') : t('sidebar.actions.delete'),
        {
          confirmButtonText: recipient
            ? t('sidebar.actions.removeFromLibrary')
            : t('common.delete'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    if (item.kind === 'diagram') {
      if (diagram?.share_role === 'recipient') {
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
      notify.successKey('mindmate.collabSavedDeleted')
      notifyMindmateSeminarLibraryChanged({ sessionId: item.id })
      return
    }
    const snapshot = mindMateStore.conversations.find((row) => row.id === item.id)
    mindMateStore.deleteConversation(item.id)
    deleteConversation(
      { convId: item.id, ...conversationRoute(item.id) },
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

  async function exportDiagramItem(item: LibraryResource, format: string): Promise<void> {
    const prepared = await beginExportSavePrompt(
      canvasExportSuggestedFilename(item.title || t('sidebar.history.untitled'), format)
    )
    if (prepared === 'cancelled') {
      return
    }
    const result = await savedDiagramsStore.getDiagram(item.id)
    if (!result.ok) {
      clearPendingExportSave()
      notify.errorKey(libraryExportErrorKey(format))
      return
    }
    const loading = notify.showLoading(t('canvas.topBar.export'))
    try {
      const delivered = await downloadSavedDiagram(
        result.diagram.spec,
        result.diagram.diagram_type || item.diagramType,
        format,
        result.diagram.title || item.title || '',
        t('sidebar.history.untitled')
      )
      if (delivered !== 'cancelled') {
        notify.successKey(libraryExportSuccessKey(format))
        notifyCanvasExportDelivered(delivered)
      }
    } catch (error) {
      console.error('Library diagram export failed:', error)
      notify.errorKey(libraryExportErrorKey(format))
    } finally {
      clearPendingExportSave()
      loading.close()
    }
  }

  async function moveDiagramItem(item: LibraryResource, folderId: string | null): Promise<void> {
    const ok = await savedDiagramsStore.moveDiagramToFolder(item.id, folderId)
    if (!ok) {
      notify.errorKey('sidebar.diagramHistory.moveFailed')
      return
    }
    notify.successKey(
      folderId ? 'sidebar.diagramHistory.movedToFolder' : 'sidebar.diagramHistory.removedFromFolder'
    )
  }

  async function removeItemFromLibrary(item: LibraryResource): Promise<void> {
    if (item.kind === 'diagram') {
      const diagram = savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
      if (!diagram || diagram.share_role === 'recipient') {
        return
      }
      const ok = await savedDiagramsStore.removeDiagramFromLibrary(item.id)
      if (ok) {
        notify.successKey('sidebar.recent.removedFromLibrary')
      } else {
        notify.errorKey('sidebar.recent.removeFromLibraryFailed')
      }
      return
    }
    if (item.kind === 'seminar') {
      const ok = await removeFinishedSeminarFromLibrary(item.id)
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
    if (item.kind !== 'conversation') {
      return
    }
    try {
      await removeLibraryConversation(item.id)
      await queryClient.invalidateQueries({ queryKey: difyKeys.libraryConversations() })
      try {
        await moveConversation({ conversationId: item.id, folderId: null })
      } catch {
        // Membership already dropped; a leftover folder assignment stays hidden.
      }
      notify.successKey('sidebar.recent.removedFromLibrary')
    } catch {
      notify.errorKey('sidebar.recent.removeFromLibraryFailed')
    }
  }

  async function moveConversationItem(
    item: LibraryResource,
    folderId: string | null
  ): Promise<void> {
    try {
      await moveConversation({ conversationId: item.id, folderId })
      notify.successKey(
        folderId ? 'sidebar.chatHistory.movedToFolder' : 'sidebar.chatHistory.removedFromFolder'
      )
    } catch {
      notify.errorKey('sidebar.chatHistory.moveFailed')
    }
  }

  function onCardCommand(item: LibraryResource, command: string): void {
    const clip = options.clipOf(item)
    if (clip) {
      if (command === 'rename') {
        void renameItem(item)
        return
      }
      if (command === 'delete') {
        void assets.deleteClip(clip)
      }
      return
    }
    const course = options.courseOf(item)
    if (course) {
      if (command === 'copy-link') {
        assets.openCourseShare(course)
        return
      }
      if (command === 'rename') {
        void assets.renameCourse(course)
        return
      }
      if (command === 'replace') {
        assets.replaceCourseId.value = course.id
        return
      }
      if (command === 'replace-folder') {
        assets.replaceCourseFolderId.value = course.id
        return
      }
      if (command === 'delete') {
        void assets.deleteCourse(course)
      }
      return
    }
    const design = options.designOf(item)
    if (design) {
      if (command === 'download') {
        void assets.downloadDesign(design)
        return
      }
      if (command === 'rename') {
        void assets.renameDesign(design)
        return
      }
      if (command === 'delete') {
        void assets.deleteDesign(design)
      }
      return
    }
    const sheet = options.sheetOf(item)
    if (sheet) {
      if (command === 'download') {
        void assets.downloadSheet(sheet)
        return
      }
      if (command === 'delete') {
        void assets.deleteSheet(sheet)
      }
      return
    }
    if (command === 'copy') {
      void copyDiagramItem(item)
      return
    }
    if (command === 'pin') {
      void pinItem(item)
      return
    }
    if (command === 'rename') {
      void renameItem(item)
      return
    }
    if (command === 'remove-library') {
      void removeItemFromLibrary(item)
      return
    }
    if (command === 'delete') {
      void deleteItem(item)
      return
    }
    if (command.startsWith('export:') && item.kind === 'diagram') {
      void exportDiagramItem(item, command.slice(7))
      return
    }
    if (command === 'unfile') {
      if (item.kind === 'diagram') {
        void moveDiagramItem(item, null)
        return
      }
      if (item.kind === 'conversation') {
        void moveConversationItem(item, null)
      }
      return
    }
    if (command.startsWith('folder:')) {
      const folderId = command.slice(7)
      if (item.kind === 'diagram') {
        void moveDiagramItem(item, folderId)
        return
      }
      if (item.kind === 'conversation') {
        void moveConversationItem(item, folderId)
      }
    }
  }

  function openItem(item: LibraryResource): void {
    if (item.kind === 'conversation_clip') {
      const clip = options.clipOf(item)
      void assets.openClip(
        clip ?? {
          id: item.id,
          title: item.title,
          message_count: 0,
          created_at: '',
          updated_at: '',
        }
      )
      return
    }
    const design = options.designOf(item)
    if (design) {
      void assets.openDesign(design)
      return
    }
    const sheet = options.sheetOf(item)
    if (sheet) {
      void assets.openSheet(sheet)
      return
    }
    const course = options.courseOf(item)
    if (course) {
      openLibraryCourseResource(course.share_path)
      return
    }
    if (item.kind === 'diagram') {
      void router.push({ path: '/canvas', query: { diagramId: item.id } })
      return
    }
    if (item.kind === 'seminar') {
      const seminar = options.seminars.value.find((row) => row.session_id === item.id)
      if (seminar) {
        openLibraryMindmateSeminar(seminar)
        return
      }
      openSavedMindmateSeminar(item.id)
      return
    }
    if (item.kind === 'conversation') {
      openLibraryConversation(item.id, item.title, conversationRoute(item.id))
    }
  }

  return {
    viewerTitle: assets.viewerTitle,
    viewerFormat: assets.viewerFormat,
    viewerBlob: assets.viewerBlob,
    viewerDesign: assets.viewerDesign,
    exportingDesign: assets.exportingDesign,
    exportOpenDesign: assets.exportOpenDesign,
    clipViewer: assets.clipViewer,
    onCardCommand,
    openItem,
    closeViewer: assets.closeViewer,
    onViewerFailed: assets.onViewerFailed,
    replaceCourseId: assets.replaceCourseId,
    replaceCourseFolderId: assets.replaceCourseFolderId,
    shareCourse: assets.shareCourse,
    shareOpen: assets.shareOpen,
  }
}

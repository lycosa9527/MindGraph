/**
 * Open, pin, rename, copy, and delete cards on the My library All and seminar tabs.
 */
import { type Ref, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ElMessageBox } from 'element-plus'

import { useLanguage, useNotifications } from '@/composables'
import {
  useDeleteConversation,
  usePinConversation,
  useRenameConversation,
} from '@/composables/queries/useDifyMutations'
import type { LibrarySeminarRow } from '@/composables/sidebar/librarySeminars'
import type { LibraryResource } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useMindMateStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  type LibraryLearningSheet,
  deleteLibraryLearningSheet,
  downloadLibraryLearningSheet,
  fetchLibraryLearningSheetBlob,
} from '@/utils/libraryLearningSheets'
import {
  openLibraryConversation,
  openLibraryMindmateSeminar,
  openSavedMindmateSeminar,
} from '@/utils/mindmateSeminarLibrarySave'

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
  itemTitle: (item: LibraryResource) => string
  sheetOf: (item: LibraryResource) => LibraryLearningSheet | undefined
  canCopyDiagram: (item: LibraryResource) => boolean
}) {
  const { t } = useLanguage()
  const notify = useNotifications()
  const router = useRouter()
  const mindMateStore = useMindMateStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { mutate: pinConversation } = usePinConversation()
  const { mutate: renameConversation } = useRenameConversation()
  const { mutate: deleteConversation } = useDeleteConversation()

  const viewerTitle = ref('')
  const viewerFormat = ref<'pdf' | 'docx'>('pdf')
  const viewerBlob = ref<Blob | null>(null)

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

  async function renameItem(item: LibraryResource): Promise<void> {
    const currentName = item.title.trim()
    const name = await promptLibraryName(
      t,
      t('sidebar.actions.rename'),
      t('sidebar.diagramHistory.renamePrompt'),
      currentName
    )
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
      if (response.ok) {
        options.seminars.value = options.seminars.value.map((row) =>
          row.session_id === item.id ? { ...row, title: name } : row
        )
      }
      return
    }
    mindMateStore.renameConversation(item.id, name)
    renameConversation({ convId: item.id, name, ...conversationRoute(item.id) })
  }

  async function pinItem(item: LibraryResource): Promise<void> {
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
      if (response.ok) {
        options.seminars.value = options.seminars.value.map((row) =>
          row.session_id === item.id ? { ...row, pinned: !item.pinned } : row
        )
      }
      return
    }
    pinConversation({ convId: item.id, ...conversationRoute(item.id) })
  }

  function closeViewer(): void {
    viewerTitle.value = ''
    viewerBlob.value = null
  }

  function onViewerFailed(): void {
    closeViewer()
    notify.errorKey('sidebar.resource.learningSheetOpenFailed')
  }

  async function openSheet(sheet: LibraryLearningSheet): Promise<void> {
    try {
      const blob = await fetchLibraryLearningSheetBlob(sheet.id)
      if (!blob) {
        notify.errorKey('sidebar.resource.learningSheetOpenFailed')
        return
      }
      closeViewer()
      viewerTitle.value = sheet.title
      viewerFormat.value = sheet.file_format
      viewerBlob.value = blob
    } catch {
      notify.errorKey('sidebar.resource.learningSheetOpenFailed')
    }
  }

  async function downloadSheet(sheet: LibraryLearningSheet): Promise<void> {
    const ok = await downloadLibraryLearningSheet(sheet)
    if (!ok) {
      notify.errorKey('sidebar.resource.learningSheetDownloadFailed')
    }
  }

  async function deleteSheet(sheet: LibraryLearningSheet): Promise<void> {
    try {
      await ElMessageBox.confirm(
        t('sidebar.resource.learningSheetDeleteConfirm'),
        t('sidebar.resource.learningSheetDeleteTitle'),
        {
          confirmButtonText: t('common.ok'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    const ok = await deleteLibraryLearningSheet(sheet.id)
    if (!ok) {
      notify.errorKey('sidebar.resource.learningSheetDeleteFailed')
      return
    }
    options.sheets.value = options.sheets.value.filter((item) => item.id !== sheet.id)
    notify.successKey('sidebar.resource.learningSheetDeleted')
  }

  async function deleteItem(item: LibraryResource): Promise<void> {
    const sheet = options.sheetOf(item)
    if (sheet) {
      await deleteSheet(sheet)
      return
    }
    try {
      await ElMessageBox.confirm(options.itemTitle(item), t('sidebar.actions.delete'), {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      })
    } catch {
      return
    }
    if (item.kind === 'diagram') {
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
      return
    }
    mindMateStore.deleteConversation(item.id)
    deleteConversation({ convId: item.id, ...conversationRoute(item.id) })
  }

  function onCardCommand(item: LibraryResource, command: string): void {
    const sheet = options.sheetOf(item)
    if (sheet) {
      if (command === 'download') {
        void downloadSheet(sheet)
        return
      }
      if (command === 'delete') {
        void deleteSheet(sheet)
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
    if (command === 'delete') {
      void deleteItem(item)
    }
  }

  function openItem(item: LibraryResource): void {
    const sheet = options.sheetOf(item)
    if (sheet) {
      void openSheet(sheet)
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
    openLibraryConversation(item.id, item.title)
  }

  return {
    viewerTitle,
    viewerFormat,
    viewerBlob,
    onCardCommand,
    openItem,
    closeViewer,
    onViewerFailed,
  }
}

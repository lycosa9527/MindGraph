/**
 * Diagram tab of My library: user folders on top, unfiled diagrams below.
 * Each card shows the type preview on the left and the name and date on the right.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { ElMessageBox } from 'element-plus'

import { useLanguage, useNotifications } from '@/composables'
import {
  patchMyLibraryViewState,
  readMyLibraryViewState,
} from '@/composables/sidebar/myLibraryViewState'
import { type DiagramSheetKind, matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { diagramsInFolder } from '@/composables/sidebar/useDiagramArchiveHistory'
import { useLibraryFolderDrag } from '@/composables/sidebar/useLibraryFolderDrag'
import { type SavedDiagram, useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { DiagramType } from '@/types'
import { formatDiagramCountLabel } from '@/utils/diagramLimit'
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
import type { LibraryFolderStyle } from '@/utils/libraryFolderStyle'
import { diagramInMyLibrary } from '@/utils/libraryMembership'
import { notifyCanvasExportDelivered } from '@/utils/notifyCanvasExportDelivered'

export function useMyLibraryDiagramPane(
  searchQuery: () => string,
  sheetKind: () => DiagramSheetKind = () => 'all'
) {
  const KNOWN_TYPES = new Set<DiagramType>([
    'circle_map',
    'bubble_map',
    'double_bubble_map',
    'tree_map',
    'brace_map',
    'flow_map',
    'multi_flow_map',
    'bridge_map',
    'concept_map',
    'mindmap',
    'mind_map',
  ])

  const { t } = useLanguage()
  const notify = useNotifications()
  const router = useRouter()
  const savedDiagramsStore = useSavedDiagramsStore()
  const enteredFolderId = ref<string | null>(readMyLibraryViewState().diagramFolderId)
  const createDialogOpen = ref(false)
  const importDialogOpen = ref(false)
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
  } = useLibraryFolderDrag(async (diagramId, folderId) => {
    const diagram = savedDiagramsStore.diagrams.find((item) => item.id === diagramId)
    if (!diagram) {
      return
    }
    await moveDiagram(diagram, folderId)
  })

  function bindNameInput(el: unknown): void {
    nameInputEl.value = el instanceof HTMLInputElement ? el : null
  }

  function diagramHaystack(diagram: SavedDiagram): string {
    const folder = savedDiagramsStore.folders.find((item) => item.id === diagram.folder_id)
    return [
      diagram.title || t('sidebar.history.untitled'),
      typeLabel(diagram.diagram_type),
      folder?.name ?? '',
    ].join(' ')
  }

  function diagramMatchesSheetKind(diagram: SavedDiagram): boolean {
    if (sheetKind() === 'canvas') {
      return diagram.is_learning_sheet !== true
    }
    if (sheetKind() === 'learning_sheet') {
      return diagram.is_learning_sheet === true
    }
    return true
  }

  function diagramVisible(diagram: SavedDiagram): boolean {
    return (
      diagramInMyLibrary(diagram) &&
      diagramMatchesSheetKind(diagram) &&
      matchesSearchQuery(diagramHaystack(diagram), searchQuery())
    )
  }

  const allFolders = computed(() => savedDiagramsStore.folders)
  const folders = computed(() => {
    const query = searchQuery().trim()
    if (!query) {
      return allFolders.value
    }
    return allFolders.value.filter((folder) => {
      const hasVisibleDiagram = savedDiagramsStore.diagrams.some(
        (diagram) => diagram.folder_id === folder.id && diagramVisible(diagram)
      )
      if (matchesSearchQuery(folder.name, query)) {
        return true
      }
      return hasVisibleDiagram
    })
  })
  const styleFolder = computed(
    () => allFolders.value.find((folder) => folder.id === styleFolderId.value) ?? null
  )
  const enteredFolder = computed(
    () => allFolders.value.find((folder) => folder.id === enteredFolderId.value) ?? null
  )
  const folderIds = computed(() => new Set(allFolders.value.map((folder) => folder.id)))
  const unfiled = computed(() =>
    savedDiagramsStore.diagrams
      .filter((diagram) => !diagram.folder_id || !folderIds.value.has(diagram.folder_id))
      .filter((diagram) => diagramVisible(diagram))
      .sort(byRecent)
  )
  const savedCountLabel = computed(() =>
    formatDiagramCountLabel(savedDiagramsStore.savedDiagramCount, savedDiagramsStore.maxDiagrams)
  )
  const hasContent = computed(
    () =>
      savedDiagramsStore.diagrams.some((diagram) => diagramInMyLibrary(diagram)) ||
      savedDiagramsStore.folders.length > 0
  )

  onMounted(() => {
    void savedDiagramsStore.fetchDiagrams()
  })

  watch(enteredFolder, (folder) => {
    if (enteredFolderId.value && !folder) {
      enteredFolderId.value = null
    }
  })

  watch(enteredFolderId, (folderId) => {
    patchMyLibraryViewState({ diagramFolderId: folderId })
  })

  function byRecent(a: SavedDiagram, b: SavedDiagram): number {
    if (a.is_pinned !== b.is_pinned) {
      return a.is_pinned ? -1 : 1
    }
    return (Date.parse(b.updated_at) || 0) - (Date.parse(a.updated_at) || 0)
  }

  function diagramsFor(folderId: string): SavedDiagram[] {
    return diagramsInFolder(savedDiagramsStore.diagrams, folderId).filter((diagram) =>
      diagramVisible(diagram)
    )
  }

  function typeLabel(diagramType: string): string {
    const key = diagramType === 'mind_map' ? 'mindmap' : diagramType
    if (!KNOWN_TYPES.has(key as DiagramType) && key !== 'mind_map') {
      return t('sidebar.resource.diagram')
    }
    return t(`sidebar.diagramType.${key === 'mindmap' ? 'mindmap' : diagramType}`)
  }

  function formatStamp(iso: string): string {
    const date = new Date(iso)
    if (Number.isNaN(date.getTime())) {
      return ''
    }
    const pad = (value: number): string => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  }

  function itemMeta(diagram: SavedDiagram): string {
    const time = formatStamp(diagram.updated_at)
    const label = typeLabel(diagram.diagram_type)
    return time ? `${label} | ${time}` : label
  }

  function openDiagram(diagram: SavedDiagram): void {
    void router.push({ path: '/canvas', query: { diagramId: String(diagram.id) } })
  }

  function enterFolder(folderId: string): void {
    enteredFolderId.value = folderId
  }

  function leaveFolder(): void {
    enteredFolderId.value = null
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
      void deleteFolder(folderId)
    }
  }

  function createFolder(): void {
    createDialogOpen.value = true
  }

  async function onCreateFolder(payload: {
    name: string
    style: LibraryFolderStyle
  }): Promise<void> {
    const created = await savedDiagramsStore.createFolder(payload.name, payload.style)
    if (created) {
      notify.successKey('sidebar.diagramHistory.folderCreated')
      return
    }
    notify.errorKey('sidebar.diagramHistory.folderCreateFailed')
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
    const current = allFolders.value.find((folder) => folder.id === folderId)
    if (!current || current.style === payload.style) {
      return
    }
    const ok = await savedDiagramsStore.updateFolderStyle(folderId, payload.style)
    if (ok) {
      notify.successKey('sidebar.diagramHistory.folderStyleUpdated')
    } else {
      notify.errorKey('sidebar.diagramHistory.folderStyleUpdateFailed')
    }
  }

  function onDiagramDragStart(diagram: SavedDiagram, event: DragEvent): void {
    onItemDragStart(diagram.id, event)
  }

  function openDiagramCard(diagram: SavedDiagram): void {
    if (dragMoved.value) {
      return
    }
    openDiagram(diagram)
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
    const ok = await savedDiagramsStore.renameFolder(folderId, name)
    if (ok) {
      notify.successKey('sidebar.diagramHistory.folderRenamed')
    } else {
      notify.errorKey('sidebar.diagramHistory.folderRenameFailed')
    }
  }

  async function deleteFolder(folderId: string): Promise<void> {
    try {
      await ElMessageBox.confirm(
        t('sidebar.diagramHistory.folderDeleteConfirm'),
        t('sidebar.diagramHistory.folderDeleteTitle'),
        {
          confirmButtonText: t('common.ok'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    const ok = await savedDiagramsStore.deleteFolder(folderId)
    if (ok) {
      if (enteredFolderId.value === folderId) {
        enteredFolderId.value = null
      }
      notify.successKey('sidebar.diagramHistory.folderDeleted')
    } else {
      notify.errorKey('sidebar.diagramHistory.folderDeleteFailed')
    }
  }

  async function moveDiagram(diagram: SavedDiagram, folderId: string | null): Promise<void> {
    const ok = await savedDiagramsStore.moveDiagramToFolder(diagram.id, folderId)
    if (!ok) {
      notify.errorKey('sidebar.diagramHistory.moveFailed')
      return
    }
    notify.successKey(
      folderId ? 'sidebar.diagramHistory.movedToFolder' : 'sidebar.diagramHistory.removedFromFolder'
    )
  }

  async function renameDiagram(diagram: SavedDiagram): Promise<void> {
    if (diagram.share_role === 'recipient') {
      return
    }
    const currentName = diagram.title || ''
    const name = await promptLibraryName(
      t,
      t('sidebar.diagramHistory.renameTitle'),
      t('sidebar.diagramHistory.renamePrompt'),
      currentName
    )
    if (!name || name === currentName) {
      return
    }
    const ok = await savedDiagramsStore.updateDiagram(diagram.id, { title: name })
    if (!ok) {
      notify.errorKey('sidebar.diagramHistory.renameFailed')
    }
  }

  async function pinDiagram(diagram: SavedDiagram): Promise<void> {
    const ok = await savedDiagramsStore.pinDiagram(diagram.id, !diagram.is_pinned)
    if (!ok) {
      notify.errorKey('sidebar.diagramHistory.pinFailed')
    }
  }

  async function exportDiagram(diagram: SavedDiagram, format: string): Promise<void> {
    const prepared = await beginExportSavePrompt(
      canvasExportSuggestedFilename(diagram.title || t('sidebar.history.untitled'), format)
    )
    if (prepared === 'cancelled') {
      return
    }
    const result = await savedDiagramsStore.getDiagram(diagram.id)
    if (!result.ok) {
      clearPendingExportSave()
      notify.errorKey(libraryExportErrorKey(format))
      return
    }
    const loading = notify.showLoading(t('canvas.topBar.export'))
    try {
      const delivered = await downloadSavedDiagram(
        result.diagram.spec,
        result.diagram.diagram_type || diagram.diagram_type,
        format,
        result.diagram.title || diagram.title || '',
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

  async function copyDiagram(diagram: SavedDiagram): Promise<void> {
    if (diagram.share_role === 'recipient') {
      return
    }
    const previousError = savedDiagramsStore.error
    const copied = await savedDiagramsStore.duplicateDiagram(diagram.id)
    if (copied) {
      notify.successKey('sidebar.diagramHistory.duplicated')
      return
    }
    if (savedDiagramsStore.error && savedDiagramsStore.error !== previousError) {
      return
    }
    notify.errorKey('sidebar.diagramHistory.duplicateFailed')
  }

  async function removeDiagramFromLibrary(diagram: SavedDiagram): Promise<void> {
    if (diagram.share_role === 'recipient') {
      return
    }
    const ok = await savedDiagramsStore.removeDiagramFromLibrary(diagram.id)
    if (ok) {
      notify.successKey('sidebar.recent.removedFromLibrary')
    } else {
      notify.errorKey('sidebar.recent.removeFromLibraryFailed')
    }
  }

  async function deleteDiagram(diagram: SavedDiagram): Promise<void> {
    const recipient = diagram.share_role === 'recipient'
    try {
      await ElMessageBox.confirm(
        diagram.title || t('sidebar.history.untitled'),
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
    if (recipient) {
      const removed = await savedDiagramsStore.removeSharedDiagram(diagram.id)
      if (removed) {
        notify.successKey('sidebar.share.removed')
      } else {
        notify.errorKey('sidebar.share.removeFailed')
      }
      return
    }
    const ok = await savedDiagramsStore.deleteDiagram(diagram.id)
    if (ok) {
      notify.successKey('sidebar.diagramHistory.deleted')
    } else {
      notify.errorKey('sidebar.diagramHistory.deleteFailed')
    }
  }

  function onDiagramCommand(diagram: SavedDiagram, command: string): void {
    if (command === 'pin') {
      void pinDiagram(diagram)
      return
    }
    if (command === 'rename') {
      void renameDiagram(diagram)
      return
    }
    if (command.startsWith('export:')) {
      void exportDiagram(diagram, command.slice(7))
      return
    }
    if (command === 'copy') {
      void copyDiagram(diagram)
      return
    }
    if (command === 'remove-library') {
      void removeDiagramFromLibrary(diagram)
      return
    }
    if (command === 'delete') {
      void deleteDiagram(diagram)
      return
    }
    if (command === 'unfile') {
      void moveDiagram(diagram, null)
      return
    }
    if (command.startsWith('folder:')) {
      void moveDiagram(diagram, command.slice(7))
    }
  }

  return {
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
  }
}

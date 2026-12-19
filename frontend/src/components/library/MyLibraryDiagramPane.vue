<script setup lang="ts">
/**
 * Diagram tab of My library: user folders on top, unfiled diagrams below.
 * Each card shows the type preview on the left and the name and date on the right.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { ElDropdown, ElDropdownItem, ElDropdownMenu, ElMessageBox } from 'element-plus'

import { ChevronLeft, MoreHorizontal, Plus, Upload } from '@lucide/vue'

import I18nTooltip from '@/components/common/I18nTooltip.vue'
import LibraryDiagramCardMenu from '@/components/library/LibraryDiagramCardMenu.vue'
import LibraryFileImportDialog from '@/components/library/LibraryFileImportDialog.vue'
import LibraryFolderCreateDialog from '@/components/library/LibraryFolderCreateDialog.vue'
import LibraryFolderIcon from '@/components/library/LibraryFolderIcon.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import { useLanguage, useNotifications } from '@/composables'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { diagramsInFolder } from '@/composables/sidebar/useDiagramArchiveHistory'
import type { SavedDiagram } from '@/stores/savedDiagrams'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { DiagramType } from '@/types'
import { formatDiagramCountLabel } from '@/utils/diagramLimit'
import {
  downloadSavedDiagram,
  libraryExportErrorKey,
  libraryExportSuccessKey,
} from '@/utils/exportSavedDiagram'
import type { LibraryFolderStyle } from '@/utils/libraryFolderStyle'

const props = withDefaults(
  defineProps<{
    searchQuery?: string
  }>(),
  { searchQuery: '' }
)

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
const enteredFolderId = ref<string | null>(null)
const createDialogOpen = ref(false)
const importDialogOpen = ref(false)
const styleDialogOpen = ref(false)
const styleFolderId = ref<string | null>(null)
const editingFolderId = ref<string | null>(null)
const editingName = ref('')
const nameInputEl = ref<HTMLInputElement | null>(null)
const draggingDiagramId = ref<string | null>(null)
const dropFolderId = ref<string | null>(null)
const dragMoved = ref(false)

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

function diagramMatchesSearch(diagram: SavedDiagram): boolean {
  return matchesSearchQuery(diagramHaystack(diagram), props.searchQuery)
}

function diagramVisible(diagram: SavedDiagram): boolean {
  return diagramMatchesSearch(diagram)
}

const allFolders = computed(() => savedDiagramsStore.folders)
const folders = computed(() => {
  const query = props.searchQuery.trim()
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

onMounted(() => {
  void savedDiagramsStore.fetchDiagrams()
})

watch(enteredFolder, (folder) => {
  if (enteredFolderId.value && !folder) {
    enteredFolderId.value = null
  }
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

async function onCreateFolder(payload: { name: string; style: LibraryFolderStyle }): Promise<void> {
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
  draggingDiagramId.value = diagram.id
  dragMoved.value = true
  event.dataTransfer?.setData('text/plain', diagram.id)
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
  }
}

function onDiagramDragEnd(): void {
  draggingDiagramId.value = null
  dropFolderId.value = null
  window.setTimeout(() => {
    dragMoved.value = false
  }, 0)
}

function onFolderDragOver(folderId: string, event: DragEvent): void {
  if (!draggingDiagramId.value) {
    return
  }
  event.preventDefault()
  dropFolderId.value = folderId
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = 'move'
  }
}

function onFolderDragLeave(folderId: string, event: DragEvent): void {
  const next = event.relatedTarget
  if (
    next instanceof Node &&
    event.currentTarget instanceof Node &&
    event.currentTarget.contains(next)
  ) {
    return
  }
  if (dropFolderId.value === folderId) {
    dropFolderId.value = null
  }
}

async function onFolderDrop(folderId: string): Promise<void> {
  const diagramId = draggingDiagramId.value
  draggingDiagramId.value = null
  dropFolderId.value = null
  if (!diagramId) {
    return
  }
  const diagram = savedDiagramsStore.diagrams.find((item) => item.id === diagramId)
  if (!diagram) {
    return
  }
  await moveDiagram(diagram, folderId)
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
  }
}

async function renameDiagram(diagram: SavedDiagram): Promise<void> {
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
  await savedDiagramsStore.updateDiagram(diagram.id, { title: name })
}

async function exportDiagram(diagram: SavedDiagram, format: string): Promise<void> {
  const result = await savedDiagramsStore.getDiagram(diagram.id)
  if (!result.ok) {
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
    }
  } catch (error) {
    console.error('Library diagram export failed:', error)
    notify.errorKey(libraryExportErrorKey(format))
  } finally {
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

async function deleteDiagram(diagram: SavedDiagram): Promise<void> {
  try {
    await ElMessageBox.confirm(
      diagram.title || t('sidebar.history.untitled'),
      t('sidebar.actions.delete'),
      {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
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
    void savedDiagramsStore.pinDiagram(diagram.id, !diagram.is_pinned)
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
</script>

<template>
  <div class="diagram-pane">
    <section
      v-if="enteredFolder"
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
        v-if="diagramsFor(enteredFolder.id).length === 0"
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
        <MyLibraryResourceCard
          v-for="diagram in diagramsFor(enteredFolder.id)"
          :key="diagram.id"
          kind="diagram"
          :title="diagram.title || t('sidebar.history.untitled')"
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
              show-unfile
              @command="(command: string) => onDiagramCommand(diagram, command)"
            />
          </template>
        </MyLibraryResourceCard>
      </div>
    </section>

    <template v-else>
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
          v-if="unfiled.length === 0"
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
          <MyLibraryResourceCard
            v-for="diagram in unfiled"
            :key="diagram.id"
            kind="diagram"
            :title="diagram.title || t('sidebar.history.untitled')"
            :meta="itemMeta(diagram)"
            members=""
            icon-class="is-diagram"
            icon-label=""
            :can-manage="true"
            :pinned="diagram.is_pinned"
            :diagram-type="diagram.diagram_type"
            draggable
            @dragstart="onDiagramDragStart(diagram, $event)"
            @dragend="onDiagramDragEnd"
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

<style scoped>
.diagram-pane {
  padding-top: 20px;
}

.diagram-pane-block + .diagram-pane-block {
  margin-top: 28px;
}

.diagram-pane-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-right: 4px;
}

.diagram-pane-head-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.diagram-pane-import {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 10px;
  border: 1px solid #2563eb;
  border-radius: 0;
  background: #fff;
  color: #2563eb;
  font-size: 13px;
  cursor: pointer;
}

.diagram-pane-import:hover {
  background: #eff6ff;
}

.diagram-pane-block h2 {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0;
  color: #111827;
  font-size: 15px;
  font-weight: 600;
}

.diagram-pane-quota {
  color: #6b7280;
  font-size: 13px;
  font-weight: 500;
  cursor: default;
}

.diagram-pane-empty {
  margin: 12px 0 0;
  color: #a8a29e;
  font-size: 13px;
}

.diagram-folder-back {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 0;
  background: transparent;
  color: #111827;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
}

.diagram-pane-folders {
  display: flex;
  flex-wrap: wrap;
  gap: 20px 24px;
  margin-top: 12px;
}

.diagram-folder-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 132px;
  gap: 8px;
  border-radius: 16px;
  padding: 4px;
}

.diagram-folder-card :deep(.library-folder-tile) {
  transition: transform 0.18s ease;
}

.diagram-folder-card:hover :deep(.library-folder-tile),
.diagram-folder-card.is-drop-target :deep(.library-folder-tile) {
  transform: translateY(-6px);
}

.diagram-folder-card.is-drop-target {
  background: #eff6ff;
}

.diagram-folder-create {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 120px;
  height: 120px;
  margin: 4px;
  border: 1.5px dashed #cbd5e1;
  border-radius: 22px;
  background: transparent;
  color: #94a3b8;
  cursor: pointer;
}

.diagram-folder-create:hover {
  border-color: #93c5fd;
  background: #f8fbff;
  color: #2563eb;
}

.diagram-folder-caption {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 28px;
  gap: 2px;
}

.diagram-folder-name,
.diagram-folder-name-input {
  flex: 1 1 auto;
  min-width: 0;
  padding: 2px 4px;
  border: 0;
  background: transparent;
  color: #111827;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
  text-align: center;
}

.diagram-folder-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.diagram-folder-name-input {
  border-radius: 8px;
  outline: 1px solid #93c5fd;
  background: #fff;
}

.diagram-folder-more {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #9ca3af;
  opacity: 0;
  cursor: pointer;
}

.diagram-folder-card:hover .diagram-folder-more,
.diagram-folder-card:focus-within .diagram-folder-more {
  opacity: 1;
}

.diagram-folder-more:hover {
  background: #f3f4f6;
  color: #4b5563;
}

.diagram-pane-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
  margin-top: 12px;
}

.diagram-pane-list--nested {
  margin-top: 0;
}

.diagram-pane-list .diagram-pane-empty {
  grid-column: 1 / -1;
  margin-top: 0;
}
</style>

<style>
.library-diagram-card-menu .diagram-submenu-item {
  padding: 0;
}

.library-diagram-card-menu .diagram-submenu-item .el-dropdown,
.library-diagram-card-menu .diagram-submenu-item .el-tooltip__trigger {
  display: flex;
  width: 100%;
}

.library-diagram-card-menu .diagram-submenu-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  box-sizing: border-box;
  width: 100%;
  padding: 5px 16px;
  line-height: 22px;
}

.library-diagram-card-menu .diagram-submenu-caret {
  margin-left: auto;
  color: #9ca3af;
}
</style>

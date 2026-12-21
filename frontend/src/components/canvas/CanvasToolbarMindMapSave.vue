<script setup lang="ts">
/**
 * File-tab save control: click Save to persist now; the chevron lists folders.
 */
import { computed, ref, watch } from 'vue'

import { ElDropdown } from 'element-plus'

import { ChevronDown, FolderPlus, Save } from '@lucide/vue'

import { useMindMapRibbonActions } from '@/canvas-ribbon/useMindMapRibbonActions'
import MmToolbarLabel from '@/components/canvas/MmToolbarLabel.vue'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import LibraryFolderCreateDialog from '@/components/library/LibraryFolderCreateDialog.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useAuthStore, useSavedDiagramsStore } from '@/stores'
import type { LibraryFolderStyle } from '@/utils/libraryFolderStyle'

const props = withDefaults(
  defineProps<{
    shortLabels?: boolean
  }>(),
  { shortLabels: false }
)

const { t } = useLanguage()
const notify = useNotifications()
const ribbon = useMindMapRibbonActions()
const authStore = useAuthStore()
const savedDiagramsStore = useSavedDiagramsStore()

const dropdownOpen = ref(false)
const createDialogOpen = ref(false)
const foldersLoading = ref(false)

const folders = computed(() => savedDiagramsStore.folders)
const currentFolderId = computed(() => {
  const diagramId = savedDiagramsStore.activeDiagramId
  if (!diagramId) return null
  return savedDiagramsStore.diagrams.find((diagram) => diagram.id === diagramId)?.folder_id ?? null
})
const showFolderLoading = computed(
  () => foldersLoading.value && folders.value.length === 0 && !savedDiagramsStore.foldersLoadFailed
)
const showFolderEmpty = computed(
  () => !foldersLoading.value && folders.value.length === 0 && !savedDiagramsStore.foldersLoadFailed
)

watch(dropdownOpen, (open) => {
  if (!open) return
  foldersLoading.value = true
  void savedDiagramsStore.fetchDiagrams().finally(() => {
    foldersLoading.value = false
  })
})

function requireLogin(): boolean {
  if (authStore.isAuthenticated) return true
  notify.warningKey('editor.saveNeedsLogin')
  return false
}

function saveToFolder(folderId: string): void {
  dropdownOpen.value = false
  if (!requireLogin()) return
  ribbon.requestSave(folderId)
}

function openCreateFolder(): void {
  dropdownOpen.value = false
  if (!requireLogin()) return
  createDialogOpen.value = true
}

async function onCreateFolder(payload: { name: string; style: LibraryFolderStyle }): Promise<void> {
  if (!requireLogin()) return
  const folder = await savedDiagramsStore.createFolder(payload.name, payload.style)
  if (!folder) {
    notify.errorKey('sidebar.diagramHistory.folderCreateFailed')
    return
  }
  ribbon.requestSave(folder.id)
}
</script>

<template>
  <div
    class="mm-save-split"
    data-testid="mindmap-ribbon-save"
  >
    <I18nTooltip
      k="canvas.ribbon.tip.save"
      placement="bottom"
      :disabled="dropdownOpen"
    >
      <span class="inline-flex shrink-0">
        <button
          type="button"
          class="mm-btn mm-save-split__main"
          data-testid="mindmap-ribbon-save-now"
          :aria-label="t('common.save')"
          @click="ribbon.requestSave()"
        >
          <Save class="w-4 h-4" />
          <MmToolbarLabel
            class="mm-btn__label"
            k="common.save"
            :short="props.shortLabels"
          />
        </button>
      </span>
    </I18nTooltip>
    <ElDropdown
      v-model:visible="dropdownOpen"
      trigger="click"
      placement="bottom-start"
      popper-class="mm-toolbar-popper mm-toolbar-popper--save"
    >
      <button
        type="button"
        class="mm-btn mm-save-split__menu"
        data-testid="mindmap-ribbon-save-menu"
        :aria-label="t('canvas.ribbon.saveMenu')"
        :aria-expanded="dropdownOpen"
      >
        <ChevronDown
          :size="12"
          class="mm-btn__chevron"
        />
      </button>
      <template #dropdown>
        <div
          class="mm-panel mm-panel--list"
          role="menu"
        >
          <p class="mm-save-split__heading">
            <I18nText k="canvas.ribbon.saveToFolder" />
          </p>
          <p
            v-if="savedDiagramsStore.foldersLoadFailed"
            class="mm-save-split__hint"
          >
            <I18nText k="canvas.ribbon.saveToFolderLoadFailed" />
          </p>
          <p
            v-else-if="showFolderLoading"
            class="mm-save-split__hint"
          >
            <I18nText k="common.loading" />
          </p>
          <p
            v-else-if="showFolderEmpty"
            class="mm-save-split__hint"
          >
            <I18nText k="canvas.ribbon.saveToFolderEmpty" />
          </p>
          <div
            v-else-if="folders.length > 0"
            class="mm-panel--scrollable mm-save-split__folders"
          >
            <button
              v-for="folder in folders"
              :key="folder.id"
              type="button"
              class="mm-list-item"
              :class="{ 'is-active': currentFolderId === folder.id }"
              role="menuitem"
              :data-testid="`mindmap-ribbon-save-folder-${folder.id}`"
              @click="saveToFolder(folder.id)"
            >
              <span class="mm-list-item__label">{{ folder.name }}</span>
            </button>
          </div>
          <button
            type="button"
            class="mm-list-item mm-list-item--divided"
            role="menuitem"
            data-testid="mindmap-ribbon-save-folder-new"
            @click="openCreateFolder"
          >
            <FolderPlus class="w-4 h-4" />
            <span class="mm-list-item__label">
              <I18nText k="canvas.ribbon.saveToFolderNew" />
            </span>
          </button>
        </div>
      </template>
    </ElDropdown>
    <LibraryFolderCreateDialog
      v-model="createDialogOpen"
      @confirm="onCreateFolder"
    />
  </div>
</template>

<style scoped>
.mm-save-split {
  display: inline-flex;
  align-items: stretch;
  flex-shrink: 0;
}

.mm-save-split__main {
  border-top-right-radius: 0;
  border-bottom-right-radius: 0;
  padding-right: 6px;
}

.mm-save-split__menu {
  border-top-left-radius: 0;
  border-bottom-left-radius: 0;
  padding-left: 2px;
  padding-right: 4px;
  min-width: 18px;
}

.mm-save-split__heading {
  margin: 0;
  padding: 8px 10px 4px;
  color: #6b7280;
  font-size: 11px;
  font-weight: 600;
}

.mm-save-split__hint {
  margin: 0;
  padding: 6px 10px 8px;
  color: #9ca3af;
  font-size: 12px;
}

.mm-save-split__folders {
  max-height: min(240px, 50vh);
}

:global(.dark) .mm-save-split__heading {
  color: #a8a29e;
}

:global(.dark) .mm-save-split__hint {
  color: #78716c;
}
</style>

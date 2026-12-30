<script setup lang="ts">
/**
 * Card overflow menu for a saved library diagram.
 * Archive and export open a hover submenu of folders or file formats.
 */
import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import { Archive, ChevronRight, Download, MoreHorizontal } from '@lucide/vue'

import { useLanguage } from '@/composables'
import type { DiagramFolder, SavedDiagram } from '@/stores/savedDiagrams'
import { LIBRARY_DIAGRAM_EXPORT_ITEMS } from '@/utils/exportSavedDiagram'

defineProps<{
  diagram: SavedDiagram
  folders: DiagramFolder[]
  showArchive?: boolean
  showUnfile?: boolean
}>()

const emit = defineEmits<{
  command: [command: string]
}>()

const { t } = useLanguage()

function onCommand(command: string): void {
  emit('command', command)
}
</script>

<template>
  <ElDropdown
    trigger="click"
    popper-class="user-dropdown-popper library-diagram-card-menu"
    @command="onCommand"
  >
    <button
      type="button"
      class="diagram-card-more"
      :aria-label="t('sidebar.actions.moveToFolder')"
      @click.stop
    >
      <MoreHorizontal :size="16" />
    </button>
    <template #dropdown>
      <ElDropdownMenu>
        <ElDropdownItem
          v-if="showUnfile"
          command="unfile"
        >
          <I18nText k="sidebar.actions.removeFromFolder" />
        </ElDropdownItem>
        <ElDropdownItem
          v-if="(showArchive || showUnfile) && folders.length > 0"
          class="diagram-submenu-item"
        >
          <ElDropdown
            trigger="hover"
            placement="right-start"
            popper-class="user-dropdown-popper library-diagram-card-menu"
            @command="onCommand"
          >
            <span
              class="diagram-submenu-trigger"
              @click.stop
            >
              <Archive :size="14" />
              <span><I18nText k="sidebar.actions.archive" /></span>
              <ChevronRight
                :size="14"
                class="diagram-submenu-caret"
              />
            </span>
            <template #dropdown>
              <ElDropdownMenu>
                <ElDropdownItem
                  v-for="folder in folders"
                  :key="folder.id"
                  :command="`folder:${folder.id}`"
                >
                  {{ folder.name }}
                </ElDropdownItem>
              </ElDropdownMenu>
            </template>
          </ElDropdown>
        </ElDropdownItem>
        <ElDropdownItem class="diagram-submenu-item">
          <ElDropdown
            trigger="hover"
            placement="right-start"
            popper-class="user-dropdown-popper library-diagram-card-menu"
            @command="onCommand"
          >
            <span
              class="diagram-submenu-trigger"
              @click.stop
            >
              <Download :size="14" />
              <span><I18nText k="sidebar.actions.export" /></span>
              <ChevronRight
                :size="14"
                class="diagram-submenu-caret"
              />
            </span>
            <template #dropdown>
              <ElDropdownMenu>
                <ElDropdownItem
                  v-for="item in LIBRARY_DIAGRAM_EXPORT_ITEMS"
                  :key="item.command"
                  :command="`export:${item.command}`"
                  :divided="item.divided"
                >
                  <I18nText :k="item.labelKey" />
                </ElDropdownItem>
              </ElDropdownMenu>
            </template>
          </ElDropdown>
        </ElDropdownItem>
        <ElDropdownItem
          v-if="diagram.share_role !== 'recipient'"
          command="copy"
        >
          <I18nText k="sidebar.actions.copy" />
        </ElDropdownItem>
        <ElDropdownItem command="pin">
          <I18nText
            v-if="diagram.is_pinned"
            k="sidebar.actions.unpin"
          /><I18nText
            v-else
            k="sidebar.actions.pinToTop"
          />
        </ElDropdownItem>
        <ElDropdownItem
          v-if="diagram.share_role !== 'recipient'"
          command="rename"
        >
          <I18nText k="sidebar.actions.rename" />
        </ElDropdownItem>
        <ElDropdownItem
          v-if="diagram.share_role !== 'recipient'"
          command="remove-library"
        >
          <I18nText k="sidebar.actions.removeFromWorksLibrary" />
        </ElDropdownItem>
        <ElDropdownItem command="delete">
          <I18nText
            v-if="diagram.share_role === 'recipient'"
            k="sidebar.actions.removeFromLibrary"
          /><I18nText
            v-else
            k="sidebar.actions.delete"
          />
        </ElDropdownItem>
      </ElDropdownMenu>
    </template>
  </ElDropdown>
</template>

<style scoped>
.diagram-card-more {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border: 0;
  border-radius: 999px;
  background: #f5f5f4;
  color: #78716c;
  cursor: pointer;
}

.diagram-card-more:hover {
  background: #e7e5e4;
  color: #1c1917;
}
</style>

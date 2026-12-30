<script setup lang="ts">
/**
 * One recent-history row: library mark, title, live collab badge, and hover edit menu.
 * Folder filing stays in My library.
 */
import { computed, ref } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import {
  Edit3,
  FolderMinus,
  FolderPlus,
  LogOut,
  MoreHorizontal,
  PanelsTopLeft,
  Pin,
  Power,
  Share2,
  Trash2,
} from '@lucide/vue'

import ConversationSparkleIcon from '@/components/library/ConversationSparkleIcon.vue'
import DiagramPreviewSvg from '@/components/mindgraph/DiagramPreviewSvg.vue'
import DiagramShareDialog from '@/components/sidebar/DiagramShareDialog.vue'
import CollabLiveBadge from '@/components/social/CollabLiveBadge.vue'
import { useLanguage } from '@/composables'
import type { RecentHistoryRecord } from '@/composables/sidebar/recentHistory'
import type { DiagramType } from '@/types'

const props = defineProps<{
  item: RecentHistoryRecord
  title: string
  active: boolean
  markClass: string
  modeLabel: string
  diagramType: DiagramType
  collabLive: boolean
  canShare: boolean
  recipient: boolean
  seminarLive: boolean
  seminarOwned: boolean
  seminarInLibrary: boolean
  unreadCount: number
  canSaveToLibrary: boolean
  canRemoveFromLibrary: boolean
}>()

const emit = defineEmits<{
  open: []
  command: [command: string]
  saveLibrary: []
}>()

const { t } = useLanguage()
const shareOpen = ref(false)

const menuKind = computed(() => {
  if (props.item.kind === 'seminar' && props.seminarLive) {
    return 'seminar-live'
  }
  if (props.item.kind === 'seminar') {
    return props.seminarOwned ? 'manage' : 'none'
  }
  if (props.item.kind === 'task') {
    return 'task'
  }
  return 'manage'
})

function onMenuCommand(command: string): void {
  if (command === 'share') {
    shareOpen.value = true
    return
  }
  emit('command', command)
}
</script>

<template>
  <div
    class="sidebar-recent-item"
    :class="{ 'is-active': props.active }"
    @click="emit('open')"
  >
    <span
      class="sidebar-recent-mark"
      :class="props.markClass"
    >
      <ConversationSparkleIcon
        v-if="props.item.kind === 'conversation'"
        :size="16"
      />
      <span
        v-else-if="props.item.kind === 'seminar'"
        class="sidebar-recent-mode"
        >{{ props.modeLabel }}</span
      >
      <PanelsTopLeft
        v-else-if="props.item.kind === 'task'"
        :size="16"
      />
      <DiagramPreviewSvg
        v-else
        :type="props.diagramType"
      />
    </span>
    <span class="sidebar-recent-item-title">{{ props.title }}</span>
    <span
      v-if="props.unreadCount > 0"
      class="sidebar-recent-unread"
      :aria-label="t('mindmate.seminarUnreadBadge', { n: props.unreadCount })"
    >
      {{ props.unreadCount > 99 ? '99+' : props.unreadCount }}
    </span>
    <CollabLiveBadge
      v-if="props.collabLive"
      :title="t('sidebar.diagramHistory.collabLive')"
    />
    <button
      v-if="props.canSaveToLibrary"
      type="button"
      class="sidebar-recent-library-btn"
      :aria-label="t('sidebar.actions.saveToLibrary')"
      :title="t('sidebar.actions.saveToLibrary')"
      @click.stop="emit('saveLibrary')"
    >
      <FolderPlus :size="16" />
    </button>
    <ElDropdown
      v-if="menuKind !== 'none'"
      trigger="click"
      placement="bottom-end"
      popper-class="user-dropdown-popper"
      class="sidebar-recent-more-menu"
      @click.stop
      @command="onMenuCommand"
    >
      <button
        type="button"
        class="sidebar-recent-more-btn"
        :aria-label="t(menuKind === 'task' ? 'sidebar.actions.delete' : 'sidebar.actions.rename')"
        @click.stop
      >
        <MoreHorizontal :size="16" />
      </button>
      <template #dropdown>
        <ElDropdownMenu>
          <template v-if="menuKind === 'seminar-live'">
            <ElDropdownItem
              v-if="props.seminarOwned"
              command="end-seminar"
            >
              <Power
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="mindmate.collabEndSeminar" />
            </ElDropdownItem>
            <ElDropdownItem
              v-else
              command="leave-seminar"
            >
              <LogOut
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="mindmate.collabLeaveSeminar" />
            </ElDropdownItem>
          </template>
          <template v-else-if="menuKind === 'task'">
            <ElDropdownItem
              divided
              command="delete"
            >
              <Trash2
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="sidebar.actions.delete" />
            </ElDropdownItem>
          </template>
          <template v-else>
            <ElDropdownItem
              v-if="props.item.kind !== 'seminar' || props.seminarInLibrary"
              command="pin"
            >
              <Pin
                :size="14"
                class="sidebar-recent-menu-icon"
                :class="{ 'is-pinned': props.item.pinned }"
              />
              <I18nText
                v-if="props.item.pinned"
                k="sidebar.actions.unpin"
              /><I18nText
                v-else
                k="sidebar.actions.pinToTop"
              />
            </ElDropdownItem>
            <ElDropdownItem command="rename">
              <Edit3
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="sidebar.actions.rename" />
            </ElDropdownItem>
            <ElDropdownItem
              v-if="props.canShare"
              command="share"
            >
              <Share2
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="sidebar.actions.share" />
            </ElDropdownItem>
            <ElDropdownItem
              v-if="props.canRemoveFromLibrary"
              command="remove-library"
            >
              <FolderMinus
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="sidebar.actions.removeFromWorksLibrary" />
            </ElDropdownItem>
            <ElDropdownItem
              v-if="props.item.kind === 'diagram' && props.collabLive"
              command="stop-collab"
            >
              <Power
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText k="sidebar.actions.turnOffOnlineCollab" />
            </ElDropdownItem>
            <ElDropdownItem
              divided
              command="delete"
            >
              <Trash2
                :size="14"
                class="sidebar-recent-menu-icon"
              />
              <I18nText
                v-if="props.recipient"
                k="sidebar.actions.removeFromLibrary"
              /><I18nText
                v-else
                k="sidebar.actions.delete"
              />
            </ElDropdownItem>
          </template>
        </ElDropdownMenu>
      </template>
    </ElDropdown>
    <DiagramShareDialog
      v-if="props.item.kind === 'diagram'"
      v-model="shareOpen"
      :diagram-id="props.item.id"
    />
  </div>
</template>

<style scoped>
.sidebar-recent-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  border: 0;
  background: transparent;
  color: #6b7280;
  font-size: 13px;
  text-align: left;
  padding: 7px 8px;
  border-radius: 8px;
  cursor: pointer;
}

.sidebar-recent-item:hover,
.sidebar-recent-item.is-active {
  background: #f5f5f4;
  color: #1c1917;
}

.sidebar-recent-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  flex-shrink: 0;
}

.sidebar-recent-mark.is-conversation {
  color: #ec4899;
}

.sidebar-recent-mark.is-task {
  color: #2855be;
}

.sidebar-recent-mark.is-seminar-org {
  color: #7c3aed;
}

.sidebar-recent-mark.is-seminar-cross {
  color: #3ac3b8;
}

.sidebar-recent-mark.is-seminar-ended {
  color: #111827;
}

.sidebar-recent-mode {
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
}

.sidebar-recent-mark.is-diagram :deep(.diagram-preview) {
  width: 20px;
  height: 20px;
  aspect-ratio: auto;
}

.sidebar-recent-item-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
  flex: 1 1 auto;
}

.sidebar-recent-unread {
  flex-shrink: 0;
  min-width: 1.125rem;
  padding: 0 0.35rem;
  border-radius: 9999px;
  background: #ef4444;
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.125rem;
  text-align: center;
}

.sidebar-recent-more-menu {
  flex-shrink: 0;
}

.sidebar-recent-library-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: #78716c;
  opacity: 0;
  cursor: pointer;
  flex-shrink: 0;
}

.sidebar-recent-item:hover .sidebar-recent-library-btn,
.sidebar-recent-item.is-active .sidebar-recent-library-btn {
  opacity: 1;
}

.sidebar-recent-library-btn:hover {
  background: #e7e5e4;
  color: #1c1917;
}

.sidebar-recent-more-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: #78716c;
  opacity: 0;
  cursor: pointer;
}

.sidebar-recent-item:hover .sidebar-recent-more-btn,
.sidebar-recent-item.is-active .sidebar-recent-more-btn {
  opacity: 1;
}

.sidebar-recent-more-btn:hover {
  background: #e7e5e4;
  color: #1c1917;
}

.sidebar-recent-menu-icon {
  margin-right: 8px;
  vertical-align: -2px;
}

.sidebar-recent-menu-icon.is-pinned {
  color: #f59e0b;
  transform: rotate(45deg);
}
</style>

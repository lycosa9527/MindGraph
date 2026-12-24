<script setup lang="ts">
/**
 * One library card: icon, title, meta, optional members, and the more menu.
 * Diagrams show the type preview used on the diagram tab.
 */
import { computed } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import { Archive, ChevronRight, MoreHorizontal } from '@lucide/vue'
import FileText from 'kubai-icons-vue/duotone/icons/file-text'

import ConversationSparkleIcon from '@/components/library/ConversationSparkleIcon.vue'
import DiagramPreviewSvg from '@/components/mindgraph/DiagramPreviewSvg.vue'
import MindMapNavIcon from '@/components/sidebar/MindMapNavIcon.vue'
import { useLanguage } from '@/composables'
import type { ResourceKind } from '@/composables/sidebar/myResourceLibrary'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'
import type { DiagramType } from '@/types'

const KNOWN_DIAGRAM_TYPES = new Set<DiagramType>([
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

const props = withDefaults(
  defineProps<{
    kind: ResourceKind
    title: string
    meta: string
    members: string
    iconClass: string
    iconLabel: string
    canManage: boolean
    pinned: boolean
    folders?: Array<{ id: string; name: string }>
    filed?: boolean
    draggable?: boolean
    sheetActions?: boolean
    courseActions?: boolean
    diagramType?: string
    showCopy?: boolean
  }>(),
  {
    folders: () => [],
    filed: false,
    draggable: false,
    sheetActions: false,
    courseActions: false,
    diagramType: '',
    showCopy: false,
  }
)

const emit = defineEmits<{
  open: []
  command: [command: string]
  dragstart: [event: DragEvent]
  dragend: []
}>()

const { t } = useLanguage()
const isListView = useMyLibraryListView()
const markSize = computed(() => (isListView.value ? 20 : 26))

const previewType = computed((): DiagramType => {
  const mapped = props.diagramType === 'mind_map' ? 'mindmap' : props.diagramType
  return KNOWN_DIAGRAM_TYPES.has(mapped as DiagramType) ? (mapped as DiagramType) : 'mindmap'
})
</script>

<template>
  <article
    class="my-library-card"
    :class="{ 'is-list': isListView }"
    :draggable="props.draggable"
    @click="emit('open')"
    @dragstart="emit('dragstart', $event)"
    @dragend="emit('dragend')"
  >
    <span
      class="my-library-card-icon"
      :class="props.iconClass"
    >
      <ConversationSparkleIcon
        v-if="props.kind === 'conversation'"
        :size="markSize"
      />
      <span
        v-else-if="props.kind === 'seminar'"
        class="my-library-card-mode"
        >{{ props.iconLabel }}</span
      >
      <FileText
        v-else-if="props.kind === 'learning_sheet' || props.kind === 'course_resource'"
        :size="markSize"
        trigger="none"
      />
      <DiagramPreviewSvg
        v-else-if="props.kind === 'diagram'"
        :type="previewType"
      />
      <MindMapNavIcon
        v-else
        :size="18"
      />
    </span>
    <span class="my-library-card-copy">
      <span class="my-library-card-title">{{ props.title }}</span>
      <span class="my-library-card-meta">{{ props.meta }}</span>
      <span
        v-if="props.members"
        class="my-library-card-members"
        >{{ props.members }}</span
      >
    </span>
    <slot name="actions">
      <ElDropdown
        v-if="props.canManage"
        trigger="click"
        popper-class="user-dropdown-popper library-conversation-card-menu"
        @command="(command: string) => emit('command', command)"
        @click.stop
      >
        <button
          type="button"
          class="my-library-card-more"
          :aria-label="t('sidebar.actions.rename')"
          @click.stop
        >
          <MoreHorizontal :size="16" />
        </button>
        <template #dropdown>
          <ElDropdownMenu>
            <template v-if="props.sheetActions">
              <ElDropdownItem command="download">
                <I18nText k="sidebar.resource.learningSheetDownload" />
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="sidebar.resource.learningSheetDelete" />
              </ElDropdownItem>
            </template>
            <template v-else-if="props.courseActions">
              <ElDropdownItem command="copy-link">
                <I18nText k="sidebar.resource.courseResourceCopyLink" />
              </ElDropdownItem>
              <ElDropdownItem command="rename">
                <I18nText k="sidebar.actions.rename" />
              </ElDropdownItem>
              <ElDropdownItem class="conversation-submenu-item">
                <ElDropdown
                  trigger="hover"
                  placement="right-start"
                  popper-class="user-dropdown-popper library-conversation-card-menu"
                  @command="(command: string) => emit('command', command)"
                >
                  <span
                    class="conversation-submenu-trigger"
                    @click.stop
                  >
                    <span><I18nText k="sidebar.resource.courseResourceReplace" /></span>
                    <ChevronRight
                      :size="14"
                      class="conversation-submenu-caret"
                    />
                  </span>
                  <template #dropdown>
                    <ElDropdownMenu>
                      <ElDropdownItem command="replace">
                        <I18nText k="sidebar.resource.courseResourcePickFile" />
                      </ElDropdownItem>
                      <ElDropdownItem command="replace-folder">
                        <I18nText k="sidebar.resource.courseResourcePickFolder" />
                      </ElDropdownItem>
                    </ElDropdownMenu>
                  </template>
                </ElDropdown>
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="sidebar.actions.delete" />
              </ElDropdownItem>
            </template>
            <template v-else>
              <ElDropdownItem
                v-if="props.showCopy"
                command="copy"
              >
                <I18nText k="sidebar.actions.copy" />
              </ElDropdownItem>
              <ElDropdownItem command="pin">
                <I18nText
                  v-if="props.pinned"
                  k="sidebar.actions.unpin"
                /><I18nText
                  v-else
                  k="sidebar.actions.pinToTop"
                />
              </ElDropdownItem>
              <ElDropdownItem command="rename">
                <I18nText k="sidebar.actions.rename" />
              </ElDropdownItem>
              <ElDropdownItem
                v-if="props.filed"
                command="unfile"
              >
                <I18nText k="sidebar.actions.removeFromFolder" />
              </ElDropdownItem>
              <ElDropdownItem
                v-if="props.folders.length > 0"
                class="conversation-submenu-item"
              >
                <ElDropdown
                  trigger="hover"
                  placement="right-start"
                  popper-class="user-dropdown-popper library-conversation-card-menu"
                  @command="(command: string) => emit('command', command)"
                >
                  <span
                    class="conversation-submenu-trigger"
                    @click.stop
                  >
                    <Archive :size="14" />
                    <span><I18nText k="sidebar.actions.moveToFolder" /></span>
                    <ChevronRight
                      :size="14"
                      class="conversation-submenu-caret"
                    />
                  </span>
                  <template #dropdown>
                    <ElDropdownMenu>
                      <ElDropdownItem
                        v-for="folder in props.folders"
                        :key="folder.id"
                        :command="`folder:${folder.id}`"
                      >
                        {{ folder.name }}
                      </ElDropdownItem>
                    </ElDropdownMenu>
                  </template>
                </ElDropdown>
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="sidebar.actions.delete" />
              </ElDropdownItem>
            </template>
          </ElDropdownMenu>
        </template>
      </ElDropdown>
    </slot>
  </article>
</template>

<style scoped>
.my-library-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
  border: 1px solid #eef0f3;
  background: #fff;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  cursor: pointer;
}

.my-library-card:hover {
  border-color: #e5e7eb;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.06);
}

.my-library-card-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 10px;
  background: #f8fafc;
}

.my-library-card-icon.is-conversation {
  color: #ec4899;
}

.my-library-card-icon.is-seminar-org {
  color: #7c3aed;
}

.my-library-card-icon.is-seminar-cross {
  color: #3ac3b8;
}

.my-library-card-icon.is-seminar-ended {
  color: #111827;
}

.my-library-card-mode {
  font-size: 16px;
  font-weight: 600;
  line-height: 1;
  letter-spacing: 0.02em;
}

.my-library-card-icon.is-diagram,
.my-library-card-icon.is-learning_sheet,
.my-library-card-icon.is-course_resource {
  color: #2563eb;
}

.my-library-card-icon.is-diagram {
  overflow: hidden;
}

.my-library-card-icon :deep(.diagram-preview) {
  width: 40px;
  height: 40px;
  aspect-ratio: auto;
}

.my-library-card-copy {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.my-library-card-title {
  overflow: hidden;
  color: #111827;
  font-size: 15px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.my-library-card-meta,
.my-library-card-members {
  overflow: hidden;
  color: #9ca3af;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.my-library-card-members {
  color: #6b7280;
}

.my-library-card-more {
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

.my-library-card-more:hover {
  background: #e7e5e4;
  color: #1c1917;
}

.my-library-card.is-list {
  align-items: center;
  padding: 10px 14px;
  border-radius: 12px;
}

.my-library-card.is-list .my-library-card-icon {
  width: 32px;
  height: 32px;
  border-radius: 8px;
}

.my-library-card.is-list .my-library-card-icon :deep(.diagram-preview) {
  width: 32px;
  height: 32px;
}

.my-library-card.is-list .my-library-card-copy {
  flex-direction: row;
  align-items: center;
  gap: 12px;
}

.my-library-card.is-list .my-library-card-title {
  flex: 1 1 auto;
  min-width: 0;
}

.my-library-card.is-list .my-library-card-meta,
.my-library-card.is-list .my-library-card-members {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 42%;
}
</style>

<style>
.library-conversation-card-menu.user-dropdown-popper
  .el-dropdown-menu__item.conversation-submenu-item {
  padding: 0 !important;
}

.library-conversation-card-menu .conversation-submenu-item .el-dropdown,
.library-conversation-card-menu .conversation-submenu-item .el-tooltip__trigger {
  display: flex;
  width: 100%;
}

.library-conversation-card-menu .conversation-submenu-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  box-sizing: border-box;
  width: 100%;
  padding: 8px 14px;
  line-height: 1.4;
}

.library-conversation-card-menu .conversation-submenu-caret {
  margin-left: auto;
  color: #9ca3af;
}
</style>

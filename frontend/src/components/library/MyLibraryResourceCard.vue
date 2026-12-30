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
import LibraryLearningSheetIcon from '@/components/library/LibraryLearningSheetIcon.vue'
import LibraryWordFileIcon from '@/components/library/LibraryWordFileIcon.vue'
import DiagramPreviewSvg from '@/components/mindgraph/DiagramPreviewSvg.vue'
import MindMapNavIcon from '@/components/sidebar/MindMapNavIcon.vue'
import { useLanguage } from '@/composables'
import type { ResourceKind } from '@/composables/sidebar/myResourceLibrary'
import { useMyLibraryOwner } from '@/composables/sidebar/useMyLibraryOwner'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'
import type { DiagramType } from '@/types'
import { formatMyLibraryListTime } from '@/utils/myLibraryListTime'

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
    clipActions?: boolean
    courseActions?: boolean
    designActions?: boolean
    diagramType?: string
    showCopy?: boolean
    typeLabel?: string
    updatedAt?: number
  }>(),
  {
    folders: () => [],
    filed: false,
    draggable: false,
    sheetActions: false,
    clipActions: false,
    courseActions: false,
    designActions: false,
    diagramType: '',
    showCopy: false,
    typeLabel: '',
    updatedAt: 0,
  }
)

const emit = defineEmits<{
  open: []
  command: [command: string]
  dragstart: [event: DragEvent]
  dragend: []
}>()

const { t, currentLanguage } = useLanguage()
const isListView = useMyLibraryListView()
const { ownerName, ownerAvatar } = useMyLibraryOwner()
const markSize = computed(() => (isListView.value ? 18 : 26))
const largeMarkSize = computed(() => (isListView.value ? 22 : 34))

const previewType = computed((): DiagramType => {
  const mapped = props.diagramType === 'mind_map' ? 'mindmap' : props.diagramType
  return KNOWN_DIAGRAM_TYPES.has(mapped as DiagramType) ? (mapped as DiagramType) : 'mindmap'
})

const listType = computed(() => {
  if (props.typeLabel) {
    return props.typeLabel
  }
  if (props.kind === 'diagram') {
    const mapped = props.diagramType === 'mind_map' ? 'mindmap' : props.diagramType
    if (KNOWN_DIAGRAM_TYPES.has(mapped as DiagramType)) {
      return t(`sidebar.diagramType.${mapped}`)
    }
    return t('sidebar.resource.diagram')
  }
  if (props.kind === 'learning_sheet') {
    return t('sidebar.resource.learningSheetKind')
  }
  if (props.kind === 'conversation_clip') {
    return t('sidebar.resource.conversationClip')
  }
  if (props.kind === 'course_resource') {
    return t('sidebar.resource.courseResource')
  }
  if (props.kind === 'teaching_design') {
    return t('sidebar.resource.teachingDesign')
  }
  if (props.kind === 'seminar') {
    return t('sidebar.resource.seminar')
  }
  return t('sidebar.resource.conversation')
})

const listTime = computed(() => formatMyLibraryListTime(props.updatedAt, currentLanguage.value))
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
    <span class="my-library-card-name">
      <span
        class="my-library-card-icon"
        :class="props.iconClass"
      >
        <ConversationSparkleIcon
          v-if="props.kind === 'conversation' || props.kind === 'conversation_clip'"
          :size="markSize"
        />
        <span
          v-else-if="props.kind === 'seminar'"
          class="my-library-card-mode"
          >{{ props.iconLabel }}</span
        >
        <LibraryWordFileIcon
          v-else-if="props.kind === 'teaching_design'"
          :size="largeMarkSize"
        />
        <LibraryLearningSheetIcon
          v-else-if="props.kind === 'learning_sheet'"
          :size="largeMarkSize"
        />
        <FileText
          v-else-if="props.kind === 'course_resource'"
          :size="markSize"
          trigger="none"
        />
        <DiagramPreviewSvg
          v-else-if="props.kind === 'diagram'"
          :type="previewType"
        />
        <MindMapNavIcon
          v-else
          :size="markSize"
        />
      </span>
      <span class="my-library-card-copy">
        <span class="my-library-card-title">{{ props.title }}</span>
        <span
          v-if="!isListView"
          class="my-library-card-meta"
          >{{ props.meta }}</span
        >
        <span
          v-if="props.members"
          class="my-library-card-members"
          :title="props.members"
          >{{ props.members }}</span
        >
      </span>
    </span>
    <span
      v-if="isListView"
      class="my-library-card-type"
      >{{ listType }}</span
    >
    <span
      v-if="isListView"
      class="my-library-card-owner"
    >
      <span class="my-library-card-avatar">
        <img
          v-if="ownerAvatar.kind === 'image'"
          :src="ownerAvatar.src"
          alt=""
        />
        <span v-else>{{ ownerAvatar.text }}</span>
      </span>
      <span class="my-library-card-owner-name">{{ ownerName }}</span>
    </span>
    <span
      v-if="isListView"
      class="my-library-card-time"
      >{{ listTime }}</span
    >
    <slot name="actions">
      <span
        v-if="isListView && !props.canManage"
        class="my-library-card-more-spacer"
      />
      <ElDropdown
        v-else-if="props.canManage"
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
            <template v-if="props.designActions">
              <ElDropdownItem command="download">
                <I18nText k="sidebar.resource.teachingDesignDownload" />
              </ElDropdownItem>
              <ElDropdownItem command="rename">
                <I18nText k="sidebar.actions.rename" />
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="sidebar.resource.teachingDesignDelete" />
              </ElDropdownItem>
            </template>
            <template v-else-if="props.sheetActions">
              <ElDropdownItem command="download">
                <I18nText k="sidebar.resource.learningSheetDownload" />
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="sidebar.resource.learningSheetDelete" />
              </ElDropdownItem>
            </template>
            <template v-else-if="props.clipActions">
              <ElDropdownItem command="rename">
                <I18nText k="sidebar.actions.rename" />
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="sidebar.actions.delete" />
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
              <ElDropdownItem
                v-if="props.kind === 'conversation' || props.kind === 'seminar'"
                command="remove-library"
              >
                <I18nText k="sidebar.actions.removeFromWorksLibrary" />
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

.my-library-card-name {
  display: contents;
}

.my-library-card-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 10px;
  background: transparent;
}

.my-library-card-icon :deep(svg),
.my-library-card-icon :deep(.library-word-file-icon),
.my-library-card-icon :deep(.library-learning-sheet-icon),
.my-library-card-icon :deep(.conversation-sparkle-icon) {
  width: 26px;
  height: 26px;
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
.my-library-card-icon.is-course_resource,
.my-library-card-icon.is-teaching_design {
  color: #2563eb;
}

.my-library-card-icon.is-learning_sheet {
  color: #22c55e;
}

.my-library-card-icon.is-diagram {
  overflow: hidden;
}

.my-library-card-icon :deep(.diagram-preview) {
  width: 26px;
  height: 26px;
  aspect-ratio: auto;
}

.my-library-card-icon.is-diagram :deep(svg),
.my-library-card-icon.is-diagram :deep(.diagram-preview),
.my-library-card-icon.is-learning_sheet :deep(svg),
.my-library-card-icon.is-learning_sheet :deep(.library-learning-sheet-icon),
.my-library-card-icon.is-teaching_design :deep(svg),
.my-library-card-icon.is-teaching_design :deep(.library-word-file-icon) {
  width: 34px;
  height: 34px;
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
  display: grid;
  grid-template-columns:
    minmax(220px, 1.8fr) minmax(88px, 0.55fr) minmax(120px, 0.7fr) minmax(112px, 0.55fr)
    36px;
  align-items: center;
  gap: 12px;
  padding: 10px 8px;
  border: 0;
  border-bottom: 1px solid #f3f4f6;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}

.my-library-card.is-list:hover {
  border-color: #f3f4f6;
  background: #f8fafc;
  box-shadow: none;
}

.my-library-card.is-list .my-library-card-name {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.my-library-card.is-list .my-library-card-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: transparent;
}

.my-library-card.is-list .my-library-card-icon :deep(svg),
.my-library-card.is-list .my-library-card-icon :deep(.library-word-file-icon),
.my-library-card.is-list .my-library-card-icon :deep(.library-learning-sheet-icon),
.my-library-card.is-list .my-library-card-icon :deep(.conversation-sparkle-icon),
.my-library-card.is-list .my-library-card-icon :deep(.diagram-preview) {
  width: 18px;
  height: 18px;
}

.my-library-card.is-list .my-library-card-icon.is-diagram :deep(svg),
.my-library-card.is-list .my-library-card-icon.is-diagram :deep(.diagram-preview),
.my-library-card.is-list .my-library-card-icon.is-learning_sheet :deep(svg),
.my-library-card.is-list
  .my-library-card-icon.is-learning_sheet
  :deep(.library-learning-sheet-icon),
.my-library-card.is-list .my-library-card-icon.is-teaching_design :deep(svg),
.my-library-card.is-list .my-library-card-icon.is-teaching_design :deep(.library-word-file-icon) {
  width: 22px;
  height: 22px;
}

.my-library-card.is-list .my-library-card-mode {
  font-size: 13px;
}

.my-library-card.is-list .my-library-card-copy {
  gap: 2px;
}

.my-library-card.is-list .my-library-card-title {
  font-size: 14px;
  font-weight: 500;
}

.my-library-card.is-list .my-library-card-members {
  color: #9ca3af;
  font-size: 12px;
}

.my-library-card-type,
.my-library-card-time,
.my-library-card-owner-name {
  overflow: hidden;
  color: #6b7280;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.my-library-card-owner {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.my-library-card-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  flex-shrink: 0;
  overflow: hidden;
  border-radius: 999px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 12px;
  line-height: 1;
}

.my-library-card-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.my-library-card-more-spacer {
  width: 28px;
  height: 28px;
}

.my-library-card.is-list .my-library-card-more,
.my-library-card.is-list :deep(.diagram-card-more) {
  background: transparent;
  border-radius: 6px;
}

.my-library-card.is-list .my-library-card-more:hover,
.my-library-card.is-list :deep(.diagram-card-more:hover) {
  background: #eef2f7;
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

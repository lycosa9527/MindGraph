<script setup lang="ts">
/**
 * Private-chat reply actions: copy, like, dislike, share, regenerate, more.
 */
import { ElButton, ElDropdown, ElDropdownItem, ElDropdownMenu, ElIcon } from 'element-plus'

import { CopyDocument, RefreshRight } from '@element-plus/icons-vue'

import { Download, FolderPlus, MoreHorizontal, ThumbsDown, ThumbsUp } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import MindmateShareArrowIcon from '@/components/panels/mindmate/MindmateShareArrowIcon.vue'
import { useLanguage } from '@/composables'
import type { FeedbackRating } from '@/composables/mindmate/useMindMate'

defineProps<{
  feedback?: FeedbackRating
  canRegenerate: boolean
  regenerateDisabled: boolean
  showWordTemplateExport: boolean
  exportingWordTemplate: boolean
  archivingTeachingDesign: boolean
  showCanvasButton: boolean
  openingCanvas: boolean
  savingToLibrary: boolean
}>()

const { t } = useLanguage()

const emit = defineEmits<{
  (e: 'copy'): void
  (e: 'like'): void
  (e: 'dislike'): void
  (e: 'share'): void
  (e: 'regenerate'): void
  (e: 'saveToLibrary'): void
  (e: 'delete'): void
  (e: 'exportWordTemplate'): void
  (e: 'archiveTeachingDesign'): void
  (e: 'openCanvas'): void
}>()

function onMoreCommand(command: string | number | object): void {
  if (command === 'save') {
    emit('saveToLibrary')
    return
  }
  if (command === 'delete') {
    emit('delete')
  }
}
</script>

<template>
  <div
    class="action-bar mt-3 flex flex-wrap items-center"
    @click.stop
  >
    <I18nTooltip
      k="mindmate.tooltip.copy"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        @click="emit('copy')"
      >
        <ElIcon :size="18"><CopyDocument /></ElIcon>
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      k="mindmate.tooltip.like"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        :class="{ 'is-active': feedback === 'like' }"
        @click="emit('like')"
      >
        <ThumbsUp :size="18" />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      k="mindmate.tooltip.dislike"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        :class="{ 'is-active-dislike': feedback === 'dislike' }"
        @click="emit('dislike')"
      >
        <ThumbsDown :size="18" />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      k="mindmate.tooltip.share"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        @click="emit('share')"
      >
        <MindmateShareArrowIcon :size="17" />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      v-if="canRegenerate"
      k="mindmate.tooltip.regenerate"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        :disabled="regenerateDisabled"
        @click="emit('regenerate')"
      >
        <ElIcon :size="18"><RefreshRight /></ElIcon>
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      k="mindmate.tooltip.more"
      placement="top"
    >
      <span class="inline-flex">
        <ElDropdown
          trigger="click"
          @command="onMoreCommand"
        >
          <ElButton
            text
            class="action-btn-lg"
          >
            <MoreHorizontal :size="18" />
          </ElButton>
          <template #dropdown>
            <ElDropdownMenu>
              <ElDropdownItem
                command="save"
                :disabled="savingToLibrary"
              >
                <span class="mm-more-item">
                  <FolderPlus :size="15" />
                  <I18nText k="mindmate.saveToLibrary" />
                </span>
              </ElDropdownItem>
              <ElDropdownItem command="delete">
                <I18nText k="common.delete" />
              </ElDropdownItem>
            </ElDropdownMenu>
          </template>
        </ElDropdown>
      </span>
    </I18nTooltip>

    <button
      v-if="showWordTemplateExport"
      type="button"
      class="mindmate-stone-btn action-bar-canvas-btn"
      :class="{ 'is-busy': archivingTeachingDesign }"
      :disabled="archivingTeachingDesign"
      :title="t('mindmate.tooltip.saveTeachingDesignToLibrary')"
      @click="emit('archiveTeachingDesign')"
    >
      <FolderPlus :size="15" />
      <span class="mindmate-stone-btn__label">
        <I18nText
          k="mindmate.saveTeachingDesignToLibrary"
          dense
        />
      </span>
    </button>

    <button
      v-if="showWordTemplateExport"
      type="button"
      class="mindmate-stone-btn action-bar-canvas-btn"
      :class="{ 'is-busy': exportingWordTemplate }"
      :disabled="exportingWordTemplate"
      :title="t('mindmate.tooltip.exportWordTemplate')"
      @click="emit('exportWordTemplate')"
    >
      <Download :size="15" />
      <span class="mindmate-stone-btn__label">
        <I18nText
          k="mindmate.exportWordTemplate"
          dense
        />
      </span>
    </button>

    <ElButton
      v-if="showCanvasButton"
      size="small"
      class="mindmate-canvas-btn action-bar-canvas-btn"
      :loading="openingCanvas"
      @click="emit('openCanvas')"
    >
      <I18nText
        k="mindmate.openInCanvas"
        dense
      />
    </ElButton>
  </div>
</template>

<style scoped>
@import './mindmate.css';

.action-bar {
  gap: 4px;
}

.mm-more-item {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.action-bar :deep(.el-button + .el-button),
.action-bar :deep(.el-button.action-btn-lg) {
  margin: 0;
}

.action-bar :deep(.el-button.action-btn-lg) {
  --el-button-text-color: #6b7280;
  --el-button-hover-text-color: #374151;
  --el-button-active-text-color: #374151;
  width: 32px;
  height: 32px;
  min-width: 32px;
  padding: 4px;
  border-radius: 8px;
  color: var(--el-button-text-color);
}

.dark .action-bar :deep(.el-button.action-btn-lg) {
  --el-button-text-color: #9ca3af;
  --el-button-hover-text-color: #e5e7eb;
  --el-button-active-text-color: #e5e7eb;
}

.action-bar :deep(.el-button.action-btn-lg:hover) {
  color: var(--el-button-hover-text-color);
  background-color: #f3f4f6;
}

.dark .action-bar :deep(.el-button.action-btn-lg:hover) {
  background-color: #4b5563;
}

.action-bar :deep(.el-button.action-btn-lg.is-active) {
  --el-button-text-color: #3b82f6;
  --el-button-hover-text-color: #2563eb;
  --el-button-active-text-color: #1d4ed8;
  color: var(--el-button-text-color);
}

.action-bar :deep(.el-button.action-btn-lg.is-active:hover) {
  --el-button-text-color: #2563eb;
  color: var(--el-button-text-color);
  background-color: #dbeafe;
}

.action-bar :deep(.el-button.action-btn-lg.is-active-dislike) {
  --el-button-text-color: #ef4444;
  --el-button-hover-text-color: #dc2626;
  --el-button-active-text-color: #b91c1c;
  color: var(--el-button-text-color);
}

.action-bar :deep(.el-button.action-btn-lg.is-active-dislike:hover) {
  --el-button-text-color: #dc2626;
  color: var(--el-button-text-color);
  background-color: #fee2e2;
}
</style>

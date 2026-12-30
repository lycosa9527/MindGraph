<script setup lang="ts">
/**
 * 1:1-matching action bar under a finished MindMate seminar reply.
 */
import { computed } from 'vue'

import { ElButton, ElIcon } from 'element-plus'

import { CopyDocument, RefreshRight, Share } from '@element-plus/icons-vue'

import { CornerUpLeft, Download, FileText, FolderPlus, ThumbsDown, ThumbsUp } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import MindmateSoftIcon from '@/components/mindmate/MindmateSoftIcon.vue'
import { useLanguage } from '@/composables'
import { seminarSpectator } from '@/composables/mindmate/mindmateSeminarChrome'
import type { CollabFeedbackRating } from '@/utils/mindmateSeminarDisplay'

const props = withDefaults(
  defineProps<{
    canRegenerate: boolean
    regenerateDisabled: boolean
    feedback: CollabFeedbackRating | undefined
    showWordTemplateExport: boolean
    showConvertToDocument: boolean
    convertingDocument: boolean
    exportingWord: boolean
    archivingTeachingDesign?: boolean
    showCanvas: boolean
    openingCanvas: boolean
    highlightState?: 'none' | 'mine' | 'other'
    /** Regenerate, feedback, and share belong to a live room. */
    liveActions?: boolean
    /** Show reply, highlight, and share while the room stays read-only. */
    showcase?: boolean
  }>(),
  {
    highlightState: 'none',
    showcase: false,
  }
)

const emit = defineEmits<{
  (e: 'copy'): void
  (e: 'regenerate'): void
  (e: 'feedback', rating: 'like' | 'dislike'): void
  (e: 'reply'): void
  (e: 'highlight'): void
  (e: 'multi'): void
  (e: 'exportWord'): void
  (e: 'archiveTeachingDesign'): void
  (e: 'convertDocument'): void
  (e: 'openCanvas'): void
}>()

const { t } = useLanguage()

const highlightKey = computed(() => {
  if (props.highlightState === 'mine') {
    return 'mindmate.highlights.cancelMine'
  }
  return 'mindmate.highlights.pin'
})

function onHighlight(): void {
  emit('highlight')
}
</script>

<template>
  <div class="action-bar action-bar-visible mt-3 flex flex-wrap items-center gap-1">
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
      v-if="liveActions !== false && canRegenerate"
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
      v-if="liveActions !== false"
      k="mindmate.tooltip.like"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        :class="{ 'is-active': feedback === 'like' }"
        @click="emit('feedback', 'like')"
      >
        <ThumbsUp :size="16" />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      v-if="liveActions !== false"
      k="mindmate.tooltip.dislike"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        :class="{ 'is-active-dislike': feedback === 'dislike' }"
        @click="emit('feedback', 'dislike')"
      >
        <ThumbsDown :size="16" />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      v-if="liveActions !== false && (showcase || !seminarSpectator)"
      k="mindmate.bubble.reply"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        @click="emit('reply')"
      >
        <CornerUpLeft
          :size="16"
          :stroke-width="2"
        />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      v-if="liveActions !== false && (showcase || !seminarSpectator)"
      :k="highlightKey"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg mm-seminar-highlight-pin"
        :class="{ 'is-set': highlightState !== 'none' }"
        @click="onHighlight"
      >
        <MindmateSoftIcon
          name="highlights"
          :size="16"
        />
      </ElButton>
    </I18nTooltip>

    <I18nTooltip
      v-if="liveActions !== false && (showcase || !seminarSpectator)"
      k="mindmate.tooltip.share"
      placement="top"
    >
      <ElButton
        text
        class="action-btn-lg"
        @click="emit('multi')"
      >
        <ElIcon :size="18"><Share /></ElIcon>
      </ElButton>
    </I18nTooltip>

    <button
      v-if="liveActions !== false && showConvertToDocument && !showcase"
      type="button"
      class="mindmate-stone-btn action-bar-canvas-btn"
      :class="{ 'is-busy': convertingDocument }"
      :disabled="convertingDocument"
      :aria-busy="convertingDocument"
      :title="t('mindmate.tooltip.convertToDocument')"
      @click="emit('convertDocument')"
    >
      <FileText :size="15" />
      <span class="mindmate-stone-btn__label">
        <I18nText
          k="mindmate.convertToDocument"
          dense
        />
      </span>
    </button>

    <button
      v-if="showWordTemplateExport && !showcase"
      type="button"
      class="mindmate-stone-btn action-bar-canvas-btn"
      :class="{ 'is-busy': archivingTeachingDesign }"
      :disabled="archivingTeachingDesign"
      :aria-busy="archivingTeachingDesign"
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
      v-if="showWordTemplateExport && !showcase"
      type="button"
      class="mindmate-stone-btn action-bar-canvas-btn"
      :class="{ 'is-busy': exportingWord }"
      :disabled="exportingWord"
      :aria-busy="exportingWord"
      :title="t('mindmate.tooltip.exportWordTemplate')"
      @click="emit('exportWord')"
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
      v-if="showCanvas && !showcase"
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
@import '../panels/mindmate/mindmate.css';

.action-btn-lg.is-set {
  background: #ececf1;
  color: #9c9aa8;
}

.action-btn-lg.is-set:hover {
  background: #e4e4ea;
  color: #6b6b76;
}
</style>

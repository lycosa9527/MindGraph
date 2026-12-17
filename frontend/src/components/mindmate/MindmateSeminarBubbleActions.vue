<script setup lang="ts">
/**
 * Actions under a seminar bubble: copy, reply, highlight, share.
 * Peer bubbles reveal them on hover. Diagram replies keep them visible.
 * Observers keep copy only.
 */
import { computed } from 'vue'

import { Copy, CornerUpLeft, Share2 } from '@lucide/vue'

import I18nTooltip from '@/components/common/I18nTooltip.vue'
import MindmateSoftIcon from '@/components/mindmate/MindmateSoftIcon.vue'
import { useLanguage } from '@/composables'

const props = withDefaults(
  defineProps<{
    /** Keep the cluster on the left of a persistent stamp row. */
    inline?: boolean
    /** none = can pin; mine = I can cancel; other = someone else pinned, I can still add mine. */
    highlightState?: 'none' | 'mine' | 'other'
    /** False for 观摩学习: reply, highlight, and multi-select stay hidden. */
    writeActions?: boolean
    /** Stay on screen. Diagram replies have no assistant toolbar to carry these. */
    persistent?: boolean
  }>(),
  {
    inline: false,
    highlightState: 'none',
    writeActions: true,
    persistent: false,
  }
)

const emit = defineEmits<{
  (e: 'copy'): void
  (e: 'reply'): void
  (e: 'highlight'): void
  (e: 'multi'): void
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
  <div
    class="mm-bubble-actions"
    :class="{ 'is-inline': inline, 'is-persistent': persistent }"
  >
    <I18nTooltip
      k="mindmate.tooltip.copy"
      placement="top"
    >
      <button
        type="button"
        :aria-label="t('mindmate.tooltip.copy')"
        @click.stop="emit('copy')"
      >
        <Copy
          :size="15"
          :stroke-width="2"
        />
      </button>
    </I18nTooltip>
    <I18nTooltip
      v-if="writeActions"
      k="mindmate.bubble.reply"
      placement="top"
    >
      <button
        type="button"
        :aria-label="t('mindmate.bubble.reply')"
        @click.stop="emit('reply')"
      >
        <CornerUpLeft
          :size="15"
          :stroke-width="2"
        />
      </button>
    </I18nTooltip>
    <I18nTooltip
      v-if="writeActions"
      :k="highlightKey"
      placement="top"
    >
      <button
        type="button"
        class="mm-bubble-actions__pin mm-seminar-highlight-pin"
        :class="{ 'is-set': highlightState !== 'none' }"
        :aria-label="t(highlightKey)"
        @click.stop="onHighlight"
      >
        <MindmateSoftIcon
          name="highlights"
          :size="15"
        />
      </button>
    </I18nTooltip>
    <I18nTooltip
      v-if="writeActions"
      k="mindmate.tooltip.share"
      placement="top"
    >
      <button
        type="button"
        :aria-label="t('mindmate.tooltip.share')"
        @click.stop="emit('multi')"
      >
        <Share2
          :size="15"
          :stroke-width="2"
        />
      </button>
    </I18nTooltip>
  </div>
</template>

<style scoped>
.mm-bubble-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  width: fit-content;
  margin-top: 4px;
  padding: 2px;
  border: 1px solid #ece9f8;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 6px 16px rgba(28, 25, 23, 0.06);
  opacity: 0;
  pointer-events: none;
}

.mm-bubble-actions.is-inline {
  margin-top: 0;
  margin-left: 0;
}

.mm-bubble-actions.is-persistent {
  opacity: 1;
  pointer-events: auto;
}

.mm-bubble-actions button {
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #57534e;
  cursor: pointer;
}

.mm-bubble-actions button:hover {
  background: #f5f3ff;
  color: #6d5efc;
}

.mm-bubble-actions button.is-set {
  background: #ececf1;
  color: #9c9aa8;
}

.mm-bubble-actions button.is-set:hover {
  background: #e4e4ea;
  color: #6b6b76;
}
</style>

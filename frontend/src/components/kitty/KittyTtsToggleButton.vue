<script setup lang="ts">
/**
 * Speaker toggle for Kitty spoken replies. Preference lives in the Kitty session store.
 */
import { computed } from 'vue'

import { storeToRefs } from 'pinia'

import { Volume2, VolumeX } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { useKittySessionStore } from '@/stores/kittySession'

const props = withDefaults(
  defineProps<{
    apply: (enabled: boolean) => void
    variant?: 'panel' | 'mobile'
  }>(),
  { variant: 'panel' }
)

const { t } = useLanguage()
const { ttsEnabled } = storeToRefs(useKittySessionStore())

const label = computed(() =>
  ttsEnabled.value
    ? t('canvas.mindMapOneSentence.ttsMute')
    : t('canvas.mindMapOneSentence.ttsUnmute')
)

function handleClick(): void {
  props.apply(!ttsEnabled.value)
}
</script>

<template>
  <button
    type="button"
    class="kitty-tts-toggle"
    :class="[`kitty-tts-toggle--${variant}`, { 'kitty-tts-toggle--muted': !ttsEnabled }]"
    :aria-pressed="ttsEnabled"
    :aria-label="label"
    :title="label"
    @click="handleClick"
  >
    <Volume2
      v-if="ttsEnabled"
      class="kitty-tts-toggle__icon"
      :stroke-width="2"
    />
    <VolumeX
      v-else
      class="kitty-tts-toggle__icon"
      :stroke-width="2"
    />
  </button>
</template>

<style scoped>
.kitty-tts-toggle {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border: none;
  cursor: pointer;
}

.kitty-tts-toggle--panel {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: transparent;
  color: #64748b;
  transition:
    color 0.15s ease,
    background 0.15s ease;
}

.kitty-tts-toggle--panel:hover {
  color: #334155;
  background: #f1f5f9;
}

.kitty-tts-toggle--mobile {
  width: 36px;
  height: 36px;
  border-radius: 999px;
  background: #f3f4f6;
  color: #374151;
  border: 1px solid rgb(229 231 235 / 0.8);
}

.kitty-tts-toggle--muted {
  color: #94a3b8;
}

.kitty-tts-toggle__icon {
  width: 1.125rem;
  height: 1.125rem;
}
</style>

<script setup lang="ts">
import { ref, watch } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import type { PlayerData } from './deck'
import type { PlayerPosition } from './player'
import playerCss from './player.css?raw'
import { mountPlayer } from './player.js'

const props = defineProps<{
  pageHtml?: string
  player: PlayerData | null
  playback?: PlayerPosition
  source: boolean
}>()
const emit = defineEmits<{ playback: [position: PlayerPosition] }>()
const { t } = useLanguage()
const preview = ref<HTMLElement>()

watch(
  [preview, () => props.player, () => props.pageHtml],
  ([host, data, html], _, cleanup) => {
    if (!host || !data || html) return
    cleanup(
      mountPlayer(host, data, playerCss, undefined, {
        initial: props.playback,
        onChange: (position) => emit('playback', position),
      })
    )
  },
  { flush: 'post' }
)
</script>

<template>
  <div class="stage-wrap">
    <iframe
      v-if="pageHtml"
      class="preview page"
      sandbox="allow-scripts"
      :srcdoc="pageHtml"
      :title="t('canvas.web.preview')"
    />
    <div
      v-else
      ref="preview"
      class="preview"
      tabindex="0"
      :aria-label="t('canvas.web.preview')"
    />
  </div>
  <p class="hint">
    <I18nText
      :k="pageHtml ? 'canvas.web.pageHint' : source ? 'canvas.web.hint' : 'canvas.web.previewOnly'"
    />
  </p>
</template>

<style scoped src="./studio.css"></style>

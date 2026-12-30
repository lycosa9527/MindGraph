<script setup lang="ts">
/**
 * Zoom controls for the face-chat minutes mind-map preview.
 */
import { useVueFlow } from '@vue-flow/core'

import { Maximize2, ZoomIn, ZoomOut } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'

const emit = defineEmits<{
  fullscreen: []
  open: []
}>()

const { t } = useLanguage()
const diagramStore = useDiagramSession()
const { zoomIn, zoomOut, fitView } = useVueFlow(diagramStore.vueFlowId)

function zoomBy(direction: 1 | -1): void {
  if (direction > 0) void zoomIn({ duration: 160 })
  else void zoomOut({ duration: 160 })
}

function fit(): void {
  void fitView({ padding: 0.16, duration: 160 })
}
</script>

<template>
  <div class="mm-face-studio__map-chrome">
    <button
      type="button"
      class="mm-face-studio__icon"
      :aria-label="t('editor.zoomOut')"
      :title="t('editor.zoomOut')"
      @click="zoomBy(-1)"
    >
      <ZoomOut
        :size="15"
        :stroke-width="2"
      />
    </button>
    <button
      type="button"
      class="mm-face-studio__icon"
      :aria-label="t('editor.zoomIn')"
      :title="t('editor.zoomIn')"
      @click="zoomBy(1)"
    >
      <ZoomIn
        :size="15"
        :stroke-width="2"
      />
    </button>
    <button
      type="button"
      class="mm-face-studio__icon"
      :aria-label="t('canvas.zoomControls.fitCanvas')"
      :title="t('canvas.zoomControls.fitCanvas')"
      @click="fit"
    >
      <Maximize2
        :size="15"
        :stroke-width="2"
      />
    </button>
    <button
      type="button"
      class="mm-face-studio__ghost"
      @click="emit('fullscreen')"
    >
      <I18nText k="canvas.zoomControls.fullscreen" />
    </button>
    <button
      type="button"
      class="mm-face-studio__primary"
      @click="emit('open')"
    >
      <I18nText k="mindmate.faceChat.openInMindGraph" />
    </button>
  </div>
</template>

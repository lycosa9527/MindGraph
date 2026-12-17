<script setup lang="ts">
/**
 * One subtitle phrase drawn over its box. Sizes follow the box height so the caption
 * reads the same on the builder page, a projector, or the style preview.
 */
import { subtitleInk } from '@/config/trainingSubtitles'
import type { TrainingSubtitle } from '@/types/training'

defineProps<{
  text: string
  subtitle: TrainingSubtitle
}>()
</script>

<template>
  <div
    class="subtitle-layer"
    :class="`subtitle-layer--${subtitle.position}`"
    aria-live="polite"
  >
    <p
      v-if="text"
      class="subtitle-caption"
      :class="[`subtitle-caption--${subtitle.look}`, `subtitle-caption--${subtitle.size}`]"
      :style="{ color: subtitleInk(subtitle) }"
    >
      {{ text }}
    </p>
  </div>
</template>

<style scoped>
.subtitle-layer {
  position: absolute;
  inset: 0;
  z-index: 4300;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  container-type: size;
  pointer-events: none;
}
.subtitle-layer--top {
  justify-content: flex-start;
}
.subtitle-caption {
  max-width: 88%;
  margin: 5cqh 0;
  line-height: 1.4;
  text-align: center;
  white-space: pre-wrap;
}
.subtitle-caption--sm {
  font-size: max(11px, 3.4cqh);
}
.subtitle-caption--md {
  font-size: max(12px, 4.4cqh);
}
.subtitle-caption--lg {
  font-size: max(14px, 5.8cqh);
}
.subtitle-caption--band {
  padding: 0.25em 0.8em;
  border-radius: 0.25em;
  background: rgb(0 0 0 / 0.66);
}
.subtitle-caption--outline {
  font-weight: 700;
  text-shadow:
    0 0 2px #000,
    1px 1px 0 #000,
    -1px -1px 0 #000,
    1px -1px 0 #000,
    -1px 1px 0 #000,
    0 2px 8px rgb(0 0 0 / 0.6);
}
.subtitle-caption--card {
  padding: 0.35em 0.9em;
  border: 1px solid #e7e5e4;
  border-radius: 0.6em;
  background: #fff;
  box-shadow: 0 6px 20px rgb(28 25 23 / 0.18);
}
</style>

<script setup lang="ts">
/**
 * Brand mark for one canvas model row.
 */
import { computed } from 'vue'

import { type LlmLogoName, llmLogoUrl } from '@/config/llmLogos'

const props = withDefaults(
  defineProps<{
    name: LlmLogoName
    size?: number
  }>(),
  {
    size: 16,
  }
)

const src = computed(() => llmLogoUrl(props.name))
const px = computed(() => `${props.size}px`)
</script>

<template>
  <img
    class="canvas-llm-logo"
    :src="src"
    alt=""
    :width="size"
    :height="size"
    :style="{ width: px, height: px }"
  />
</template>

<style scoped>
.canvas-llm-logo {
  display: block;
  flex: none;
  object-fit: contain;
}
</style>

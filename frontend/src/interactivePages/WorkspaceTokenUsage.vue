<script setup lang="ts">
import { computed } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

const props = defineProps<{ tokens?: number; toolbar?: boolean }>()
const { currentLanguage, t } = useLanguage()
const amount = computed(() => props.tokens?.toLocaleString(currentLanguage.value) ?? '—')
const label = computed(() => t('canvas.web.tokensUsed', { n: amount.value }))
</script>

<template>
  <span
    class="token-usage"
    :class="{ toolbar }"
    :title="label"
  >
    <I18nText
      class="full"
      k="canvas.web.tokensUsed"
      :params="{ n: amount }"
      primary-only
    />
    <span
      class="compact-count"
      :aria-label="label"
      >{{ amount }}</span
    >
  </span>
</template>

<style scoped>
.token-usage {
  display: inline-flex;
  align-items: center;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  font-size: 13px;
  white-space: nowrap;
}
.toolbar {
  margin-inline-end: 6px;
}
.compact-count {
  display: none;
}
@container studio (width < 680px) {
  .toolbar .full {
    display: none;
  }
  .toolbar .compact-count {
    display: inline;
    font-size: 12px;
  }
}
</style>

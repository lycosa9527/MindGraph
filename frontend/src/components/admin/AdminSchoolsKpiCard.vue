<script setup lang="ts">
/**
 * Compact organization KPI chip: circular Lucide icon, label, and count.
 */
import { type Component, computed } from 'vue'

import I18nText from '@/components/common/I18nText.vue'

const props = withDefaults(
  defineProps<{
    titleKey: string
    value: number
    icon: Component
    tone?: 'org' | 'privatized'
    clickable?: boolean
    ariaLabel?: string
  }>(),
  {
    tone: 'org',
    clickable: false,
    ariaLabel: '',
  }
)

const emit = defineEmits<{
  click: [event: MouseEvent]
}>()

const displayValue = computed(() => props.value.toLocaleString())

function onClick(event: MouseEvent): void {
  if (props.clickable) {
    emit('click', event)
  }
}
</script>

<template>
  <component
    :is="clickable ? 'button' : 'article'"
    :type="clickable ? 'button' : undefined"
    class="admin-schools-kpi-card"
    :class="[`admin-schools-kpi-card--${tone}`, { 'admin-schools-kpi-card--clickable': clickable }]"
    :aria-label="clickable ? ariaLabel || undefined : undefined"
    @click="onClick"
  >
    <span
      class="admin-schools-kpi-card__icon"
      aria-hidden="true"
    >
      <component
        :is="icon"
        :size="18"
      />
    </span>
    <span class="admin-schools-kpi-card__body">
      <span class="admin-schools-kpi-card__title">
        <I18nText :k="titleKey" />
      </span>
      <span class="admin-schools-kpi-card__value">{{ displayValue }}</span>
    </span>
  </component>
</template>

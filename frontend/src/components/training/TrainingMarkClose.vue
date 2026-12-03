<script setup lang="ts">
import { X } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'

defineProps<{
  anchor?: 'corner' | 'point' | 'inline'
}>()

const emit = defineEmits<{
  close: []
}>()

const { t } = useLanguage()

function onPointer(event: PointerEvent): void {
  event.preventDefault()
  event.stopPropagation()
  emit('close')
}
</script>

<template>
  <button
    type="button"
    class="mark-close"
    :class="{ 'is-point': anchor === 'point', 'is-inline': anchor === 'inline' }"
    :aria-label="t('training.builder.removeObject')"
    :title="t('training.builder.removeObject')"
    @pointerdown="onPointer"
  >
    <X
      :size="13"
      aria-hidden="true"
    />
  </button>
</template>

<style scoped>
.mark-close {
  position: absolute;
  top: -0.55rem;
  right: -0.55rem;
  z-index: 6;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.35rem;
  height: 1.35rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.3rem;
  background: #fff;
  color: #44403c;
  box-shadow: 0 8px 20px rgb(28 25 23 / 0.12);
  cursor: pointer;
  pointer-events: auto;
}
.mark-close.is-point {
  top: auto;
  right: auto;
  transform: translate(-50%, -50%);
}
.mark-close.is-inline {
  position: static;
  top: auto;
  right: auto;
  flex: 0 0 auto;
  border-color: transparent;
  background: transparent;
  box-shadow: none;
}
.mark-close:hover {
  border-color: transparent;
  background: #fef3c7;
  color: #854d0e;
}
</style>

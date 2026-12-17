<script setup lang="ts">
import { ref } from 'vue'

import { Layers, Paintbrush } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import type { MarkOrder } from '@/composables/training/trainingMarkArrange'

defineProps<{
  painting?: boolean
  side?: 'left' | 'right'
}>()

const emit = defineEmits<{
  arrange: [order: MarkOrder]
  paint: []
}>()

const { t } = useLanguage()
const open = ref(false)

const orders: { id: MarkOrder; key: string }[] = [
  { id: 'front', key: 'training.builder.markFront' },
  { id: 'forward', key: 'training.builder.markForward' },
  { id: 'backward', key: 'training.builder.markBackward' },
  { id: 'back', key: 'training.builder.markBack' },
]

function pick(order: MarkOrder): void {
  open.value = false
  emit('arrange', order)
}
</script>

<template>
  <div
    class="object-bar"
    :class="{ 'object-bar--left': side === 'left' }"
    role="toolbar"
    :aria-label="t('training.builder.propsPane')"
    @pointerdown.stop
  >
    <div class="object-bar__layers">
      <button
        type="button"
        class="object-bar__btn"
        :class="{ 'is-on': open }"
        :title="t('training.builder.propsArrange')"
        :aria-label="t('training.builder.propsArrange')"
        :aria-expanded="open"
        @click="open = !open"
      >
        <Layers
          :size="15"
          aria-hidden="true"
        />
      </button>
      <div
        v-if="open"
        class="object-bar__menu"
        role="menu"
      >
        <button
          v-for="order in orders"
          :key="order.id"
          type="button"
          class="object-bar__item"
          role="menuitem"
          @click="pick(order.id)"
        >
          <I18nText :k="order.key" />
        </button>
      </div>
    </div>
    <button
      type="button"
      class="object-bar__btn"
      :class="{ 'is-on': painting }"
      :title="t('training.builder.formatPainter')"
      :aria-label="t('training.builder.formatPainter')"
      :aria-pressed="painting"
      @click="emit('paint')"
    >
      <Paintbrush
        :size="15"
        aria-hidden="true"
      />
    </button>
    <slot />
  </div>
</template>

<style scoped>
.object-bar {
  position: absolute;
  top: 0;
  left: calc(100% + 0.35rem);
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.12rem;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  padding: 0.28rem 0.16rem;
  box-shadow:
    0 4px 6px -1px rgb(0 0 0 / 0.07),
    0 2px 4px -2px rgb(0 0 0 / 0.05);
  rotate: calc(-1 * var(--mark-rot, 0deg));
}
.object-bar--left {
  right: calc(100% + 0.35rem);
  left: auto;
}
.object-bar__layers {
  position: relative;
}
.object-bar__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.7rem;
  height: 1.7rem;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #44403c;
  cursor: pointer;
}
.object-bar__btn:hover,
.object-bar__btn.is-on {
  background: #f5f5f4;
  color: #1c1917;
}
.object-bar__menu {
  position: absolute;
  top: 0;
  right: calc(100% + 0.28rem);
  z-index: 6;
  display: flex;
  min-width: 7.5rem;
  flex-direction: column;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
  padding: 0.25rem;
  box-shadow:
    0 4px 6px -1px rgb(0 0 0 / 0.07),
    0 2px 4px -2px rgb(0 0 0 / 0.05);
}
.object-bar--left .object-bar__menu {
  right: auto;
  left: calc(100% + 0.28rem);
}
.object-bar__item {
  border: 0;
  border-radius: 6px;
  background: transparent;
  padding: 0.32rem 0.5rem;
  color: #44403c;
  font-size: 12px;
  text-align: left;
  cursor: pointer;
}
.object-bar__item:hover {
  background: #f5f5f4;
  color: #1c1917;
}
</style>

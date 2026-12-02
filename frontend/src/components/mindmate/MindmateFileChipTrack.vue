<script setup lang="ts">
/**
 * One horizontal row of MindMate file chips, with fade arrows when it overflows.
 */
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { ChevronLeft, ChevronRight } from '@lucide/vue'

import { useLanguage } from '@/composables'

const props = defineProps<{
  /** Changes when the chips in the slot change, so the arrows remeasure. */
  revision: string
}>()

const { t } = useLanguage()
const trackRef = ref<HTMLElement | null>(null)
const canScrollLeft = ref(false)
const canScrollRight = ref(false)
let resizeObserver: ResizeObserver | null = null

function updateScroll(): void {
  const track = trackRef.value
  if (!track) {
    canScrollLeft.value = false
    canScrollRight.value = false
    return
  }
  canScrollLeft.value = track.scrollLeft > 8
  canScrollRight.value = track.scrollWidth - track.clientWidth - track.scrollLeft > 8
}

function scrollByDirection(direction: -1 | 1): void {
  const track = trackRef.value
  if (!track) {
    return
  }
  track.scrollBy({
    left: direction * Math.max(160, track.clientWidth * 0.7),
    behavior: 'smooth',
  })
}

watch(
  () => props.revision,
  async () => {
    await nextTick()
    updateScroll()
  }
)

onMounted(() => {
  updateScroll()
  const track = trackRef.value
  if (track && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      updateScroll()
    })
    resizeObserver.observe(track)
  }
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
})
</script>

<template>
  <div class="mm-chip-track">
    <div
      ref="trackRef"
      class="mm-chip-track__row"
      @scroll.passive="updateScroll"
    >
      <slot />
    </div>
    <button
      v-if="canScrollLeft"
      type="button"
      class="mm-chip-track__nav mm-chip-track__nav--prev"
      :aria-label="t('mindmate.input.filesEarlier')"
      @click="scrollByDirection(-1)"
    >
      <span class="mm-chip-track__nav-btn">
        <ChevronLeft
          :size="16"
          :stroke-width="2.4"
        />
      </span>
    </button>
    <button
      v-if="canScrollRight"
      type="button"
      class="mm-chip-track__nav mm-chip-track__nav--next"
      :aria-label="t('mindmate.input.filesMore')"
      @click="scrollByDirection(1)"
    >
      <span class="mm-chip-track__nav-btn">
        <ChevronRight
          :size="16"
          :stroke-width="2.4"
        />
      </span>
    </button>
  </div>
</template>

<style scoped>
.mm-chip-track {
  position: relative;
  width: 100%;
  margin: 0 0 2px;
}

.mm-chip-track__row {
  display: flex;
  flex-wrap: nowrap;
  gap: 8px;
  width: 100%;
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 2px;
  scrollbar-width: none;
  -ms-overflow-style: none;
}

.mm-chip-track__row::-webkit-scrollbar {
  display: none;
}

.mm-chip-track__row :deep(.mm-file-chip) {
  flex: 0 0 auto;
}

.mm-chip-track__nav {
  position: absolute;
  top: 0;
  bottom: 0;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  width: 56px;
  border: none;
  color: #6b7280;
  cursor: pointer;
}

.mm-chip-track__nav--prev {
  left: 0;
  justify-content: flex-start;
  padding: 0 0 0 2px;
  background: linear-gradient(
    270deg,
    rgb(255 255 255 / 0) 0%,
    rgb(255 255 255 / 0.55) 34%,
    rgb(255 255 255 / 0.92) 62%,
    #fff 100%
  );
}

.mm-chip-track__nav--next {
  right: 0;
  justify-content: flex-end;
  padding: 0 2px 0 0;
  background: linear-gradient(
    90deg,
    rgb(255 255 255 / 0) 0%,
    rgb(255 255 255 / 0.55) 34%,
    rgb(255 255 255 / 0.92) 62%,
    #fff 100%
  );
}

.mm-chip-track__nav-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: 1px solid #e5e7eb;
  border-radius: 999px;
  background: #fff;
  box-shadow: 0 4px 12px rgb(15 23 42 / 0.1);
}

.mm-chip-track__nav:hover .mm-chip-track__nav-btn {
  color: #111827;
  background: #f9fafb;
  border-color: #d1d5db;
}
</style>

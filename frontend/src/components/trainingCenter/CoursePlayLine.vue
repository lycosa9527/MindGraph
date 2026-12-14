<script setup lang="ts">
import { computed } from 'vue'

import { seekWithinWatched } from '@/utils/trainingCenterSeek'

const props = defineProps<{
  durationMs: number
  currentMs: number
  furthestMs: number
  chapters: Array<{ id: string; title: string; startMs: number }>
}>()

const emit = defineEmits<{
  seek: [ms: number]
}>()

const span = computed(() => Math.max(props.durationMs, 1))

function percent(ms: number): number {
  return Math.min(100, Math.max(0, (ms / span.value) * 100))
}

const watched = computed(() => percent(props.furthestMs))
const playhead = computed(() => percent(props.currentMs))

function onSeek(event: MouseEvent): void {
  const bar = event.currentTarget
  if (!(bar instanceof HTMLElement)) return
  const rect = bar.getBoundingClientRect()
  if (rect.width <= 0) return
  const ratio = (event.clientX - rect.left) / rect.width
  const target = seekWithinWatched(ratio * props.durationMs, props.furthestMs)
  if (target == null) return
  emit('seek', target)
}

function onDot(startMs: number): void {
  const target = seekWithinWatched(startMs, props.furthestMs)
  if (target == null) return
  emit('seek', target)
}
</script>

<template>
  <div
    class="play-line"
    @click="onSeek"
  >
    <span
      class="play-line-watched"
      :style="{ width: `${watched}%` }"
    />
    <button
      v-for="chapter in chapters"
      :key="chapter.id"
      type="button"
      class="play-line-dot"
      :class="{ 'is-open': chapter.startMs <= furthestMs }"
      :style="{ left: `${percent(chapter.startMs)}%` }"
      :title="chapter.title"
      @click.stop="onDot(chapter.startMs)"
    />
    <span
      class="play-line-head"
      :style="{ left: `${playhead}%` }"
    />
  </div>
</template>

<style scoped>
.play-line {
  position: relative;
  height: 18px;
  margin-top: 10px;
  border-radius: 999px;
  background: rgba(28, 25, 23, 0.18);
  cursor: pointer;
}

.play-line-watched {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  border-radius: 999px;
  background: rgba(30, 58, 95, 0.45);
}

.play-line-dot {
  position: absolute;
  top: 50%;
  width: 10px;
  height: 10px;
  margin: -5px 0 0 -5px;
  padding: 0;
  border: 2px solid #1e3a5f;
  border-radius: 999px;
  background: transparent;
  cursor: default;
}

.play-line-dot.is-open {
  background: #facc15;
  cursor: pointer;
}

.play-line-head {
  position: absolute;
  top: -2px;
  bottom: -2px;
  width: 2px;
  margin-left: -1px;
  background: #1c1917;
}
</style>

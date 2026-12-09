<script setup lang="ts">
import { computed } from 'vue'
import type { Component } from 'vue'

import {
  ArrowUpRight,
  AudioLines,
  Calendar,
  Clock,
  GalleryHorizontalEnd,
  Hash,
  Image,
  ListChecks,
  MessageSquareText,
  MousePointerClick,
  Smile,
  SquareDashed,
  Sun,
  Table2,
  Type,
  UserRound,
  Waypoints,
} from '@lucide/vue'

import type { AnimRowGlyph } from '@/config/trainingElementAnims'
import { INSERT_SHAPE_FORMS, type InsertShapeForm } from '@/config/trainingInsert'
import { shapePath } from '@/config/trainingShapes'

const props = defineProps<{
  glyph: AnimRowGlyph
}>()

const MARKS: Record<Exclude<AnimRowGlyph, `shape:${InsertShapeForm}`>, Component> = {
  diagram: SquareDashed,
  node: Waypoints,
  button: MousePointerClick,
  card: GalleryHorizontalEnd,
  text: Type,
  date: Calendar,
  time: Clock,
  slide: Hash,
  comment: MessageSquareText,
  table: Table2,
  image: Image,
  emoji: Smile,
  arrow: ArrowUpRight,
  role: UserRound,
  spotlight: Sun,
  topics: ListChecks,
  voice: AudioLines,
}

function isShapeGlyph(glyph: AnimRowGlyph): glyph is `shape:${InsertShapeForm}` {
  return glyph.startsWith('shape:')
}

function shapeForm(glyph: AnimRowGlyph): InsertShapeForm | null {
  if (!isShapeGlyph(glyph)) return null
  const form = glyph.slice('shape:'.length)
  return INSERT_SHAPE_FORMS.find((row) => row === form) ?? null
}

const shape = computed(() => shapeForm(props.glyph))
const mark = computed(() => (isShapeGlyph(props.glyph) ? null : MARKS[props.glyph]))
const path = computed(() => (shape.value ? shapePath(shape.value, 18) : ''))
</script>

<template>
  <svg
    v-if="shape"
    class="anim-glyph anim-glyph--shape"
    viewBox="0 0 100 100"
    aria-hidden="true"
  >
    <path
      :d="path"
      fill="none"
      stroke="currentColor"
      stroke-width="8"
      stroke-linejoin="round"
      stroke-linecap="round"
    />
  </svg>
  <component
    :is="mark"
    v-else-if="mark"
    class="anim-glyph"
    :size="15"
    aria-hidden="true"
  />
</template>

<style scoped>
.anim-glyph {
  flex-shrink: 0;
  color: #57534e;
}
.anim-glyph--shape {
  width: 15px;
  height: 15px;
}
</style>

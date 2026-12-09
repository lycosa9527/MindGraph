<script setup lang="ts">
/**
 * Right-click menu for slides in the filmstrip.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'

import type { SlideCommandKind } from '@/composables/training/useFilmstripSlides'

const props = defineProps<{
  x: number
  y: number
  count: number
  first: boolean
  last: boolean
  hidden: boolean
  canPaste: boolean
}>()

const emit = defineEmits<{
  command: [command: SlideCommandKind]
  close: []
}>()

const menuRef = ref<HTMLElement | null>(null)
const size = ref({ width: 0, height: 0 })

interface MenuRow {
  command: SlideCommandKind
  labelKey: string
  labelParams?: Record<string, unknown>
  keys?: string
  enabled: boolean
  danger?: boolean
}

const sections = computed<MenuRow[][]>(() => [
  [
    {
      command: 'new',
      labelKey: 'training.builder.addSlide',
      keys: 'Ctrl+M',
      enabled: true,
    },
    {
      command: 'duplicate',
      labelKey: 'training.builder.duplicateSlide',
      keys: 'Ctrl+D',
      enabled: true,
    },
  ],
  [
    {
      command: 'cut',
      labelKey: 'training.builder.markCut',
      keys: 'Ctrl+X',
      enabled: true,
    },
    {
      command: 'copy',
      labelKey: 'training.builder.markCopy',
      keys: 'Ctrl+C',
      enabled: true,
    },
    {
      command: 'paste',
      labelKey: 'training.builder.markPaste',
      keys: 'Ctrl+V',
      enabled: props.canPaste,
    },
  ],
  [
    {
      command: 'up',
      labelKey: 'training.builder.slideMoveUp',
      keys: 'Ctrl+↑',
      enabled: !props.first,
    },
    {
      command: 'down',
      labelKey: 'training.builder.slideMoveDown',
      keys: 'Ctrl+↓',
      enabled: !props.last,
    },
    {
      command: 'hide',
      labelKey: props.hidden ? 'training.builder.showSlide' : 'training.builder.hideSlide',
      enabled: true,
    },
  ],
  [
    {
      command: 'delete',
      labelKey: props.count > 1 ? 'training.builder.deleteSlides' : 'training.builder.deleteSlide',
      labelParams: props.count > 1 ? { n: props.count } : undefined,
      keys: 'Del',
      enabled: true,
      danger: true,
    },
  ],
])

const position = computed(() => {
  const left = Math.min(props.x, window.innerWidth - size.value.width - 8)
  const top = Math.min(props.y, window.innerHeight - size.value.height - 8)
  return { left: `${Math.max(8, left)}px`, top: `${Math.max(8, top)}px` }
})

function run(row: MenuRow): void {
  if (row.enabled) emit('command', row.command)
}

function onKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

function onScroll(): void {
  emit('close')
}

onMounted(() => {
  const rect = menuRef.value?.getBoundingClientRect()
  if (rect) size.value = { width: rect.width, height: rect.height }
  window.addEventListener('keydown', onKey)
  window.addEventListener('scroll', onScroll, true)
  window.addEventListener('blur', onScroll)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('scroll', onScroll, true)
  window.removeEventListener('blur', onScroll)
})
</script>

<template>
  <Teleport to="body">
    <div
      ref="menuRef"
      class="slide-menu training-stone-menu"
      role="menu"
      :style="position"
      @contextmenu.prevent
    >
      <template
        v-for="(section, sectionIndex) in sections"
        :key="sectionIndex"
      >
        <hr
          v-if="sectionIndex > 0"
          class="training-stone-menu__rule"
        />
        <button
          v-for="row in section"
          :key="row.command"
          type="button"
          role="menuitem"
          class="training-stone-menu__row"
          :class="{ 'training-stone-menu__row--danger': row.danger }"
          :disabled="!row.enabled"
          @click="run(row)"
        >
          <span><I18nText :k="row.labelKey" :params="row.labelParams" /></span>
          <kbd v-if="row.keys">{{ row.keys }}</kbd>
        </button>
      </template>
    </div>
  </Teleport>
</template>

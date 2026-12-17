<script setup lang="ts">
/**
 * Right-click menu for slide objects: clipboard, layer order, group, align and distribute.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'

import {
  AlignCenterHorizontal,
  AlignCenterVertical,
  AlignEndHorizontal,
  AlignEndVertical,
  AlignHorizontalSpaceAround,
  AlignStartHorizontal,
  AlignStartVertical,
  AlignVerticalSpaceAround,
} from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import type { MarkCommand } from '@/composables/training/useStepMarkEditor'

const props = defineProps<{
  x: number
  y: number
  count: number
  grouped: boolean
  canPaste: boolean
  canPaint: boolean
  canEdit: boolean
  canFormat: boolean
  canArrange: boolean
  canCopy: boolean
  canAnimate: boolean
}>()

const emit = defineEmits<{
  command: [command: MarkCommand]
  close: []
}>()

const { t } = useLanguage()
const menuRef = ref<HTMLElement | null>(null)
const size = ref({ width: 0, height: 0 })

interface MenuRow {
  command: MarkCommand
  labelKey: string
  keys?: string
  enabled: boolean
}

const clipRows = computed<MenuRow[]>(() => [
  {
    command: 'cut',
    labelKey: 'training.builder.markCut',
    keys: 'Ctrl+X',
    enabled: props.canCopy,
  },
  {
    command: 'copy',
    labelKey: 'training.builder.markCopy',
    keys: 'Ctrl+C',
    enabled: props.canCopy,
  },
  {
    command: 'paste',
    labelKey: 'training.builder.markPaste',
    keys: 'Ctrl+V',
    enabled: props.canPaste,
  },
  {
    command: 'duplicate',
    labelKey: 'training.builder.markDuplicate',
    keys: 'Ctrl+D',
    enabled: props.canCopy,
  },
  {
    command: 'painter',
    labelKey: 'training.builder.formatPainter',
    keys: 'Ctrl+Shift+C',
    enabled: props.canPaint,
  },
])

const orderRows = computed<MenuRow[]>(() => [
  {
    command: 'order:front',
    labelKey: 'training.builder.markFront',
    keys: 'Ctrl+Shift+]',
    enabled: props.canArrange,
  },
  {
    command: 'order:forward',
    labelKey: 'training.builder.markForward',
    keys: 'Ctrl+]',
    enabled: props.canArrange,
  },
  {
    command: 'order:backward',
    labelKey: 'training.builder.markBackward',
    keys: 'Ctrl+[',
    enabled: props.canArrange,
  },
  {
    command: 'order:back',
    labelKey: 'training.builder.markBack',
    keys: 'Ctrl+Shift+[',
    enabled: props.canArrange,
  },
])

const groupRows = computed<MenuRow[]>(() => [
  {
    command: 'group',
    labelKey: 'training.builder.markGroup',
    keys: 'Ctrl+G',
    enabled: props.count > 1,
  },
  {
    command: 'ungroup',
    labelKey: 'training.builder.markUngroup',
    keys: 'Ctrl+Shift+G',
    enabled: props.grouped,
  },
])

const alignTools = [
  { command: 'align:left', labelKey: 'training.builder.alignLeft', icon: AlignStartVertical },
  { command: 'align:hcenter', labelKey: 'training.builder.alignCenter', icon: AlignCenterVertical },
  { command: 'align:right', labelKey: 'training.builder.alignRight', icon: AlignEndVertical },
  { command: 'align:top', labelKey: 'training.builder.alignTop', icon: AlignStartHorizontal },
  {
    command: 'align:vcenter',
    labelKey: 'training.builder.alignMiddle',
    icon: AlignCenterHorizontal,
  },
  { command: 'align:bottom', labelKey: 'training.builder.alignBottom', icon: AlignEndHorizontal },
] as const

const distributeTools = [
  {
    command: 'distribute:horizontal',
    labelKey: 'training.builder.distributeHorizontal',
    icon: AlignHorizontalSpaceAround,
  },
  {
    command: 'distribute:vertical',
    labelKey: 'training.builder.distributeVertical',
    icon: AlignVerticalSpaceAround,
  },
] as const

const position = computed(() => {
  const left = Math.min(props.x, window.innerWidth - size.value.width - 8)
  const top = Math.min(props.y, window.innerHeight - size.value.height - 8)
  return { left: `${Math.max(8, left)}px`, top: `${Math.max(8, top)}px` }
})

function run(command: MarkCommand, enabled = true): void {
  if (enabled) emit('command', command)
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
      class="mark-menu training-stone-menu"
      role="menu"
      :style="position"
      @contextmenu.prevent
    >
      <template
        v-for="(section, sectionIndex) in [clipRows, orderRows, groupRows]"
        :key="sectionIndex"
      >
        <template v-if="section.some((row) => row.enabled || row.command === 'paste')">
          <button
            v-for="row in section.filter((item) => item.enabled || item.command === 'paste')"
            :key="row.command"
            type="button"
            role="menuitem"
            class="training-stone-menu__row"
            :disabled="!row.enabled"
            @click="run(row.command, row.enabled)"
          >
            <span><I18nText :k="row.labelKey" /></span>
            <kbd v-if="row.keys">{{ row.keys }}</kbd>
          </button>
          <hr class="training-stone-menu__rule" />
        </template>
      </template>
      <button
        v-if="canEdit"
        type="button"
        role="menuitem"
        class="training-stone-menu__row"
        @click="run('edit')"
      >
        <span><I18nText k="training.builder.markEditText" /></span>
      </button>
      <button
        v-if="canFormat"
        type="button"
        role="menuitem"
        class="training-stone-menu__row"
        @click="run('format')"
      >
        <span><I18nText k="training.builder.markFormat" /></span>
      </button>
      <hr
        v-if="canEdit || canFormat"
        class="training-stone-menu__rule"
      />
      <div
        v-if="count > 1"
        class="training-stone-menu__label"
      >
        <I18nText k="training.builder.markAlign" />
      </div>
      <div
        v-if="count > 1"
        class="training-stone-menu__tools"
      >
        <button
          v-for="tool in alignTools"
          :key="tool.command"
          type="button"
          class="training-stone-menu__tool"
          :title="t(tool.labelKey)"
          :aria-label="t(tool.labelKey)"
          @click="run(tool.command)"
        >
          <component
            :is="tool.icon"
            :size="14"
          />
        </button>
        <button
          v-for="tool in distributeTools"
          :key="tool.command"
          type="button"
          class="training-stone-menu__tool"
          :disabled="count < 3"
          :title="t(tool.labelKey)"
          :aria-label="t(tool.labelKey)"
          @click="run(tool.command, count > 2)"
        >
          <component
            :is="tool.icon"
            :size="14"
          />
        </button>
      </div>
      <hr
        v-if="count > 1"
        class="training-stone-menu__rule"
      />
      <button
        v-if="count < 1"
        type="button"
        role="menuitem"
        class="training-stone-menu__row"
        @click="run('selectAll')"
      >
        <span><I18nText k="training.builder.markSelectAll" /></span>
        <kbd>Ctrl+A</kbd>
      </button>
      <button
        v-if="canAnimate"
        type="button"
        role="menuitem"
        class="training-stone-menu__row"
        @click="run('animate')"
      >
        <span><I18nText k="training.builder.animAdd" /></span>
      </button>
      <button
        v-if="count > 0"
        type="button"
        role="menuitem"
        class="training-stone-menu__row training-stone-menu__row--danger"
        @click="run('delete')"
      >
        <span><I18nText k="training.builder.markDelete" /></span>
        <kbd>Del</kbd>
      </button>
    </div>
  </Teleport>
</template>

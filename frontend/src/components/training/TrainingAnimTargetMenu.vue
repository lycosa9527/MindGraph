<script setup lang="ts">
/**
 * Right-click a tab, button, or status-bar control on the slide to animate it.
 */
import { nextTick, onUnmounted, ref, watch } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { resolveTrainingAnimTarget } from '@/composables/training/trainingChromeTarget'

const props = defineProps<{
  root: HTMLElement | null
}>()

const open = ref(false)
const x = ref(0)
const y = ref(0)
const label = ref('')
const menuRef = ref<HTMLElement | null>(null)
let pending: { id: string; label: string } | null = null

/** Keep the menu on screen, next to the cursor. */
function place(clientX: number, clientY: number): void {
  const pad = 8
  const width = menuRef.value?.offsetWidth ?? 0
  const height = menuRef.value?.offsetHeight ?? 0
  const maxX = width > 0 ? window.innerWidth - width - pad : clientX
  const maxY = height > 0 ? window.innerHeight - height - pad : clientY
  x.value = Math.min(Math.max(pad, clientX), Math.max(pad, maxX))
  y.value = Math.min(Math.max(pad, clientY), Math.max(pad, maxY))
}

function close(): void {
  open.value = false
  pending = null
}

function onContext(event: MouseEvent): void {
  const root = props.root
  const target = event.target
  if (!root || !(target instanceof Element)) return
  const hit = resolveTrainingAnimTarget(target, root)
  if (!hit || hit.kind !== 'chrome') return
  event.preventDefault()
  event.stopPropagation()
  pending = { id: hit.id, label: hit.label }
  label.value = hit.label
  place(event.clientX, event.clientY)
  open.value = true
  void nextTick(() => place(event.clientX, event.clientY))
}

function add(): void {
  const target = pending
  close()
  if (!target) return
  eventBus.emit('training:anim_target_requested', target)
}

function onKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') close()
}

function onPointerDown(event: PointerEvent): void {
  const target = event.target
  if (target instanceof Element && target.closest('.anim-target-menu')) return
  close()
}

watch(
  () => props.root,
  (el, _previous, onCleanup) => {
    if (!el) return
    el.addEventListener('contextmenu', onContext, true)
    onCleanup(() => el.removeEventListener('contextmenu', onContext, true))
  },
  { immediate: true }
)

watch(open, (shown, _previous, onCleanup) => {
  if (!shown) return
  document.addEventListener('pointerdown', onPointerDown, true)
  window.addEventListener('keydown', onKey)
  onCleanup(() => {
    document.removeEventListener('pointerdown', onPointerDown, true)
    window.removeEventListener('keydown', onKey)
  })
})

onUnmounted(close)
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      ref="menuRef"
      class="anim-target-menu"
      :style="{ left: `${x}px`, top: `${y}px` }"
      @contextmenu.prevent
    >
      <button
        type="button"
        class="anim-target-menu__item"
        @click="add"
      >
        <I18nText k="training.builder.animAdd" />
        <span
          v-if="label"
          class="anim-target-menu__name"
          >{{ label }}</span
        >
      </button>
    </div>
  </Teleport>
</template>

<style scoped>
.anim-target-menu {
  position: fixed;
  z-index: 4600;
  min-width: 9rem;
  padding: 0.25rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.55rem;
  background: #fff;
  box-shadow: 0 10px 24px rgb(28 25 23 / 0.16);
}
.anim-target-menu__item {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  border: 0;
  border-radius: 0.4rem;
  background: transparent;
  padding: 0.35rem 0.5rem;
  color: #1c1917;
  font-size: 0.78rem;
  cursor: pointer;
}
.anim-target-menu__item:hover {
  background: #f5f5f4;
}
.anim-target-menu__name {
  max-width: 7rem;
  overflow: hidden;
  color: #78716c;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>

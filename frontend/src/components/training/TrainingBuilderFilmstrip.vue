<script setup lang="ts">
import { ref } from 'vue'

import { ElButton } from 'element-plus'

import { Copy, Eye, EyeOff, Lock, LockOpen, PanelLeftClose } from '@lucide/vue'

import TrainingSlideContextMenu from '@/components/training/TrainingSlideContextMenu.vue'
import TrainingSlidePreview from '@/components/training/TrainingSlidePreview.vue'
import { useLanguage } from '@/composables'
import { type SlideCommand, useFilmstripSlides } from '@/composables/training/useFilmstripSlides'
import type { TrainingCourseStep } from '@/types/training'

const props = defineProps<{
  steps: TrainingCourseStep[]
  selected: number
  thumbs?: (string | null)[]
  busy?: boolean
  readonly?: boolean
  collapsed?: boolean
  canPaste?: boolean
}>()

const emit = defineEmits<{
  select: [index: number]
  add: []
  images: [files: File[]]
  remove: [index: number]
  duplicate: [index: number]
  hide: [index: number]
  move: [from: number, to: number]
  lockArm: []
  lock: [index: number]
  slides: [command: SlideCommand]
  'update:collapsed': [value: boolean]
}>()

const { t } = useLanguage()
const imageInput = ref<HTMLInputElement | null>(null)
const rootRef = ref<HTMLElement | null>(null)
const { menu, picked, isPicked, onPick, openMenu, runCommand } = useFilmstripSlides({
  rootRef,
  count: () => props.steps.length,
  selected: () => props.selected,
  readonly: () => Boolean(props.readonly),
  select: (index) => emit('select', index),
  run: (command) => emit('slides', command),
})

function menuHidden(): boolean {
  return picked().every((index) => props.steps[index]?.hidden)
}

function pickImages(): void {
  imageInput.value?.click()
}

function onImages(event: Event): void {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const files = Array.from(input.files || [])
  input.value = ''
  if (files.length) emit('images', files)
}

const SLIDE_DRAG = 'application/x-mg-slide'
const dragFrom = ref<number | null>(null)
const dropSlot = ref<number | null>(null)

function onDragStart(event: DragEvent, index: number): void {
  if (props.readonly || !event.dataTransfer) return
  event.dataTransfer.setData(SLIDE_DRAG, String(index))
  event.dataTransfer.effectAllowed = 'move'
  dragFrom.value = index
}

function onDragOver(event: DragEvent, index: number): void {
  if (dragFrom.value === null) return
  const item = event.currentTarget
  if (!(item instanceof HTMLElement)) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  const rect = item.getBoundingClientRect()
  const row = item.parentElement && getComputedStyle(item.parentElement).flexDirection === 'row'
  const after = row
    ? event.clientX > rect.left + rect.width / 2
    : event.clientY > rect.top + rect.height / 2
  dropSlot.value = index + (after ? 1 : 0)
}

function onDrop(event: DragEvent): void {
  const from = dragFrom.value
  const slot = dropSlot.value
  onDragEnd()
  if (from === null || slot === null) return
  event.preventDefault()
  const to = slot > from ? slot - 1 : slot
  if (to !== from) emit('move', from, to)
}

function onDragEnd(): void {
  dragFrom.value = null
  dropSlot.value = null
}

function dropMark(index: number): string {
  const from = dragFrom.value
  const slot = dropSlot.value
  if (from === null || slot === null || slot === from || slot === from + 1) return ''
  if (slot === index) return 'is-drop-before'
  if (slot === index + 1 && index === props.steps.length - 1) return 'is-drop-after'
  return ''
}
</script>

<template>
  <aside
    v-show="!collapsed"
    ref="rootRef"
    class="filmstrip"
  >
    <div class="filmstrip__scroll">
      <div
        v-if="!readonly"
        class="filmstrip__actions"
      >
        <ElButton
          size="small"
          class="admin-swiss-btn filmstrip__add"
          @click="emit('add')"
        >
          <I18nText k="training.builder.addSlide" />
        </ElButton>
        <ElButton
          size="small"
          class="admin-swiss-btn filmstrip__add"
          :disabled="busy"
          @click="pickImages"
        >
          <I18nText k="training.builder.addImage" />
        </ElButton>
      </div>
      <input
        ref="imageInput"
        class="filmstrip__file"
        type="file"
        accept="image/png,image/jpeg,image/webp"
        multiple
        :aria-label="t('training.builder.addImage')"
        @change="onImages"
      />
      <div
        v-for="(step, index) in steps"
        :key="`${step.type}-${index}`"
        class="filmstrip__item"
        :class="[
          {
            'is-active': index === selected,
            'is-dragging': index === dragFrom,
            'is-hidden': step.hidden,
            'is-picked': isPicked(index),
          },
          dropMark(index),
        ]"
        :draggable="!readonly"
        @dragstart="onDragStart($event, index)"
        @dragover="onDragOver($event, index)"
        @drop="onDrop"
        @dragend="onDragEnd"
      >
        <button
          type="button"
          class="filmstrip__pick"
          @click="onPick(index, $event)"
          @contextmenu="readonly ? undefined : openMenu(index, $event)"
        >
          <TrainingSlidePreview
            :step="step"
            :index="index"
            :thumb="thumbs?.[index]"
            compact
          />
        </button>
        <button
          v-if="!readonly"
          type="button"
          class="filmstrip__lock"
          :class="{ 'is-on': Boolean(step.ui_lock || step.modal_key) }"
          :aria-pressed="Boolean(step.ui_lock || step.modal_key)"
          :aria-label="
            step.ui_lock || step.modal_key
              ? t('training.builder.unlock')
              : t('training.builder.lock')
          "
          @pointerdown="emit('lockArm')"
          @keydown.enter="emit('lockArm')"
          @keydown.space="emit('lockArm')"
          @click.stop="emit('lock', index)"
        >
          <Lock
            v-if="step.ui_lock || step.modal_key"
            class="filmstrip__lock-icon"
          />
          <LockOpen
            v-else
            class="filmstrip__lock-icon"
          />
          <I18nText
            :k="
              step.ui_lock || step.modal_key ? 'training.builder.unlock' : 'training.builder.lock'
            "
          />
        </button>
        <button
          v-if="!readonly"
          type="button"
          class="filmstrip__hide"
          :class="{ 'is-on': step.hidden }"
          :title="step.hidden ? t('training.builder.showSlide') : t('training.builder.hideSlide')"
          :aria-label="
            step.hidden ? t('training.builder.showSlide') : t('training.builder.hideSlide')
          "
          :aria-pressed="Boolean(step.hidden)"
          @click.stop="emit('hide', index)"
        >
          <EyeOff
            v-if="step.hidden"
            :size="11"
            aria-hidden="true"
          />
          <Eye
            v-else
            :size="11"
            aria-hidden="true"
          />
        </button>
        <button
          v-if="!readonly"
          type="button"
          class="filmstrip__duplicate"
          :title="t('training.builder.duplicateSlide')"
          :aria-label="t('training.builder.duplicateSlide')"
          @click.stop="emit('duplicate', index)"
        >
          <Copy
            :size="11"
            aria-hidden="true"
          />
        </button>
        <button
          v-if="!readonly"
          type="button"
          class="filmstrip__delete"
          :aria-label="t('training.builder.deleteSlide')"
          @click.stop="emit('remove', index)"
        >
          ×
        </button>
      </div>
    </div>
    <div class="filmstrip__dock">
      <button
        type="button"
        class="filmstrip__collapse"
        :title="t('training.builder.collapseSlides')"
        :aria-label="t('training.builder.collapseSlides')"
        aria-expanded="true"
        @click="emit('update:collapsed', true)"
      >
        <PanelLeftClose
          :size="18"
          aria-hidden="true"
        />
      </button>
    </div>
    <TrainingSlideContextMenu
      v-if="menu"
      :x="menu.x"
      :y="menu.y"
      :count="picked().length"
      :first="picked()[0] === 0"
      :last="picked()[0] === steps.length - 1"
      :hidden="menuHidden()"
      :can-paste="Boolean(canPaste)"
      @command="runCommand"
      @close="menu = null"
    />
  </aside>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped>
.filmstrip {
  display: flex;
  width: 11.5rem;
  min-height: 0;
  flex-shrink: 0;
  flex-direction: column;
  overflow: hidden;
  border-right: 1px solid #e7e5e4;
  background: #fff;
  padding: 0.75rem 0.75rem 0.45rem;
}
.filmstrip__scroll {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
  gap: 0.65rem;
  overflow: auto;
}
.filmstrip__dock {
  display: flex;
  flex-shrink: 0;
  justify-content: flex-start;
  padding-top: 0.35rem;
}
.filmstrip__collapse {
  display: flex;
  width: 2rem;
  height: 2rem;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #57534e;
  cursor: pointer;
}
.filmstrip__collapse:hover {
  background: #f5f5f4;
  color: #1c1917;
}
@media (max-width: 768px) {
  .filmstrip {
    width: 100%;
    max-height: 8.5rem;
    flex-direction: row;
    border-right: 0;
    border-bottom: 1px solid #e7e5e4;
  }
  .filmstrip__scroll {
    flex-direction: row;
  }
  .filmstrip__actions {
    flex-direction: row;
    align-items: center;
  }
  .filmstrip__dock {
    order: -1;
    align-self: flex-end;
    padding-top: 0;
  }
}
.filmstrip__actions {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 0.5rem;
}
.filmstrip__actions :deep(.filmstrip__add.el-button) {
  display: flex;
  width: 100%;
  margin: 0;
  box-sizing: border-box;
  justify-content: center;
}
.filmstrip__file {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
}
.filmstrip__item {
  position: relative;
  padding: 0;
  border: 2px solid transparent;
  background: transparent;
}
.filmstrip__item.is-active {
  border-color: #1c1917;
}
.filmstrip__item.is-picked:not(.is-active) {
  border-color: #a8a29e;
  background: #f5f5f4;
}
.filmstrip__item.is-dragging {
  opacity: 0.4;
}
.filmstrip__item.is-drop-before::before,
.filmstrip__item.is-drop-after::after {
  position: absolute;
  right: 0;
  left: 0;
  z-index: 6;
  height: 3px;
  border-radius: 2px;
  background: #2563eb;
  content: '';
}
.filmstrip__item.is-drop-before::before {
  top: -0.45rem;
}
.filmstrip__item.is-drop-after::after {
  bottom: -0.45rem;
}
.filmstrip__pick {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
}
.filmstrip__lock {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  margin-top: 0.3rem;
  border: 1px solid #d6d3d1;
  border-radius: 0.35rem;
  background: #fff;
  padding: 0.22rem 0.3rem;
  color: #1c1917;
  font-size: 0.68rem;
  line-height: 1.2;
  cursor: pointer;
}
.filmstrip__lock.is-on {
  border-color: #1c1917;
  background: #1c1917;
  color: #fafaf9;
}
.filmstrip__lock-icon {
  width: 0.8rem;
  height: 0.8rem;
  flex-shrink: 0;
}
.filmstrip__item.is-hidden .filmstrip__pick {
  opacity: 0.45;
}
.filmstrip__item.is-hidden :deep(.slide-preview__index) {
  text-decoration: line-through;
}
.filmstrip__hide {
  position: absolute;
  top: 0.2rem;
  right: 2.9rem;
  z-index: 5;
  display: flex;
  width: 1.15rem;
  height: 1.15rem;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 999px;
  background: rgb(28 25 23 / 0.78);
  color: #fafaf9;
  cursor: pointer;
  opacity: 0;
  pointer-events: none;
}
.filmstrip__hide.is-on,
.filmstrip__item:hover .filmstrip__hide,
.filmstrip__hide:focus-visible {
  opacity: 1;
  pointer-events: auto;
}
.filmstrip__hide:hover {
  background: #1c1917;
}
.filmstrip__duplicate {
  position: absolute;
  top: 0.2rem;
  right: 1.55rem;
  z-index: 5;
  display: flex;
  width: 1.15rem;
  height: 1.15rem;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 999px;
  background: rgb(28 25 23 / 0.78);
  color: #fafaf9;
  cursor: pointer;
  opacity: 0;
  pointer-events: none;
}
.filmstrip__item:hover .filmstrip__duplicate,
.filmstrip__duplicate:focus-visible {
  opacity: 1;
  pointer-events: auto;
}
.filmstrip__duplicate:hover {
  background: #1c1917;
}
.filmstrip__delete {
  position: absolute;
  top: 0.2rem;
  right: 0.2rem;
  z-index: 5;
  display: flex;
  width: 1.15rem;
  height: 1.15rem;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 999px;
  background: rgb(28 25 23 / 0.78);
  color: #fafaf9;
  font-size: 0.85rem;
  line-height: 1;
  cursor: pointer;
  opacity: 0;
  pointer-events: none;
}
.filmstrip__item:hover .filmstrip__delete,
.filmstrip__delete:focus-visible {
  opacity: 1;
  pointer-events: auto;
}
.filmstrip__delete:hover {
  background: #1c1917;
}
</style>

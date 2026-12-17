<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

import { Check, Loader2, Plus, Save, Sparkles, Trash2 } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { eventBus } from '@/composables/core/useEventBus'
import {
  appendTopicOption,
  preloadTopicDiagram,
  removeTopicOption,
  saveTopicDiagram,
  topicHasPreload,
} from '@/composables/training/trainingTopicCard'
import { topicOptionLabel } from '@/composables/training/trainingTopicOptions'
import { elementAnimStyle, topicAnimKey } from '@/config/trainingElementAnims'
import type { TrainingElementMotion } from '@/config/trainingElementAnims'
import type { TrainingCourseStep, TrainingTopicOption } from '@/types/training'

const props = defineProps<{
  step?: TrainingCourseStep | null
  options: TrainingTopicOption[]
  slots?: string[]
  dual?: boolean
  selectedId?: string | null
  /** Animation-column selection. One topic set, not the card. */
  animId?: string | null
  motions?: Record<string, TrainingElementMotion>
  selectable?: boolean
  editable?: boolean
}>()

const emit = defineEmits<{
  pick: [option: TrainingTopicOption]
  awake: []
}>()

const { t } = useLanguage()
const loadingId = ref('')
const savedId = ref('')
const drafting = ref(false)
const animOpen = ref(false)
const animX = ref(0)
const animY = ref(0)
const animMenuRef = ref<HTMLElement | null>(null)
const animTarget = ref<{ id: string; label: string } | null>(null)
let savedTimer = 0
const draftLeft = ref('')
const draftRight = ref('')
const draftPrompt = ref('')

const keywordSlots = computed(() => {
  if (props.slots?.length) return props.slots
  return props.dual ? ['itemA', 'itemB'] : []
})
const paired = computed(() => keywordSlots.value.length > 1)
const usesVs = computed(() => {
  const slots = keywordSlots.value
  return slots[0] === 'itemA' && slots[1] === 'itemB'
})
const leftSlot = computed(() => keywordSlots.value[0] || 'topic')
const rightSlot = computed(() => keywordSlots.value[1] || 'itemB')

const rows = computed(() => props.options || [])

function keywordAt(option: TrainingTopicOption, index: number): string {
  if (index === 0) return option.item_a || ''
  if (index === 1) return option.item_b || ''
  return ''
}

function pick(option: TrainingTopicOption): void {
  if (!props.selectable) return
  emit('pick', option)
}

function rowMotion(option: TrainingTopicOption): TrainingElementMotion | null {
  return props.motions?.[topicAnimKey(option.id)] || null
}

function rowMotionClass(option: TrainingTopicOption): string {
  const motion = rowMotion(option)
  if (!motion) return ''
  const waiting = motion.waiting ? ' elem-anim--waiting' : ''
  return `elem-anim elem-anim--${motion.effect}${waiting}`
}

function rowMotionStyle(option: TrainingTopicOption): Record<string, string> | undefined {
  const motion = rowMotion(option)
  return motion ? elementAnimStyle(motion) : undefined
}

function placeAnimMenu(): void {
  const el = animMenuRef.value
  if (!el) return
  const pad = 8
  const maxX = window.innerWidth - el.offsetWidth - pad
  const maxY = window.innerHeight - el.offsetHeight - pad
  animX.value = Math.min(Math.max(pad, animX.value), Math.max(pad, maxX))
  animY.value = Math.min(Math.max(pad, animY.value), Math.max(pad, maxY))
}

function closeAnimMenu(): void {
  animOpen.value = false
  animTarget.value = null
}

function openAnimMenu(option: TrainingTopicOption, event: MouseEvent): void {
  event.preventDefault()
  event.stopPropagation()
  if (!props.editable) return
  animTarget.value = { id: topicAnimKey(option.id), label: topicOptionLabel(option, paired.value) }
  animX.value = event.clientX
  animY.value = event.clientY
  animOpen.value = true
  void nextTick(placeAnimMenu)
}

function addAnim(): void {
  const target = animTarget.value
  closeAnimMenu()
  if (!target) return
  eventBus.emit('training:anim_target_requested', target)
}

function onAnimPointer(event: PointerEvent): void {
  const target = event.target
  if (target instanceof Element && target.closest('.topic-anim-menu')) return
  closeAnimMenu()
}

function onAnimKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') closeAnimMenu()
}

function remove(option: TrainingTopicOption): void {
  if (!props.editable || !props.step) return
  removeTopicOption(props.step, option.id)
  emit('awake')
}

function save(option: TrainingTopicOption): void {
  if (!props.editable || !props.step || loadingId.value) return
  if (!saveTopicDiagram(props.step, option)) return
  savedId.value = option.id
  window.clearTimeout(savedTimer)
  savedTimer = window.setTimeout(() => {
    savedId.value = ''
  }, 1200)
  emit('awake')
}

async function preload(option: TrainingTopicOption): Promise<void> {
  if (!props.editable || !props.step || loadingId.value) return
  loadingId.value = option.id
  const ok = await preloadTopicDiagram(props.step, option)
  loadingId.value = ''
  if (ok) emit('awake')
}

function startDraft(): void {
  draftLeft.value = ''
  draftRight.value = ''
  draftPrompt.value = ''
  drafting.value = true
}

function commitDraft(): void {
  if (!props.step) return
  const ok = appendTopicOption(props.step, {
    left: draftLeft.value,
    right: draftRight.value,
    prompt: draftPrompt.value,
  })
  if (!ok) return
  drafting.value = false
  emit('awake')
}

watch(animOpen, (shown, _previous, onCleanup) => {
  if (!shown) return
  document.addEventListener('pointerdown', onAnimPointer, true)
  window.addEventListener('keydown', onAnimKey)
  onCleanup(() => {
    document.removeEventListener('pointerdown', onAnimPointer, true)
    window.removeEventListener('keydown', onAnimKey)
  })
})

onUnmounted(() => {
  window.clearTimeout(savedTimer)
  closeAnimMenu()
})
</script>

<template>
  <div
    class="topics-mark"
    :class="{ 'topics-mark--live': selectable }"
  >
    <header class="topics-mark__head"><I18nText k="training.builder.topicLabel" /></header>
    <p
      v-if="!rows.length && !drafting"
      class="topics-mark__empty"
    >
      <I18nText k="training.builder.topicEmpty" />
    </p>
    <div
      v-for="(option, index) in rows"
      :key="option.id"
      class="topics-mark__option"
      :class="[
        {
          'is-on': selectedId === option.id,
          'is-anim': animId === topicAnimKey(option.id),
        },
        rowMotionClass(option),
      ]"
      :style="rowMotionStyle(option)"
      @contextmenu="openAnimMenu(option, $event)"
    >
      <button
        type="button"
        class="topics-mark__pick"
        :disabled="!selectable"
        @click="pick(option)"
      >
        <span class="topics-mark__num">{{ index + 1 }}</span>
        <span class="topics-mark__body">
          <template v-if="paired">
            <span class="topics-mark__key">{{ keywordAt(option, 0) }}</span>
            <span
              v-if="usesVs"
              class="topics-mark__vs"
              >vs</span
            >
            <span
              v-else
              class="topics-mark__sep"
              aria-hidden="true"
            />
            <span class="topics-mark__key">{{ keywordAt(option, 1) }}</span>
          </template>
          <span
            v-else
            class="topics-mark__key"
            >{{ topicOptionLabel(option, false) }}</span
          >
        </span>
      </button>
      <span
        v-if="editable"
        class="topics-mark__tools"
      >
        <button
          type="button"
          class="topics-mark__icon"
          :class="{ 'is-ready': topicHasPreload(option) }"
          :disabled="Boolean(loadingId)"
          :aria-label="t('sidebar.quickAccessRemote.preloadingSpec')"
          @pointerdown.stop
          @click.stop="preload(option)"
        >
          <Loader2
            v-if="loadingId === option.id"
            class="topics-mark__spin"
            :size="14"
            aria-hidden="true"
          />
          <Sparkles
            v-else
            :size="14"
            aria-hidden="true"
          />
        </button>
        <button
          type="button"
          class="topics-mark__icon"
          :class="{ 'is-ready': savedId === option.id }"
          :disabled="Boolean(loadingId)"
          :aria-label="t('training.builder.save')"
          @pointerdown.stop
          @click.stop="save(option)"
        >
          <Check
            v-if="savedId === option.id"
            :size="14"
            aria-hidden="true"
          />
          <Save
            v-else
            :size="14"
            aria-hidden="true"
          />
        </button>
        <button
          type="button"
          class="topics-mark__icon topics-mark__icon--danger"
          :aria-label="t('training.builder.topicRemove')"
          @pointerdown.stop
          @click.stop="remove(option)"
        >
          <Trash2
            :size="14"
            aria-hidden="true"
          />
        </button>
      </span>
    </div>
    <form
      v-if="editable && drafting"
      class="topics-mark__draft"
      @pointerdown.stop
      @submit.prevent="commitDraft"
      @keydown.esc.prevent="drafting = false"
    >
      <span class="topics-mark__num">{{ rows.length + 1 }}</span>
      <template v-if="paired">
        <input
          v-model="draftLeft"
          class="topics-mark__field"
          :placeholder="t(`landing.template.slot.${leftSlot}`)"
        />
        <span
          v-if="usesVs"
          class="topics-mark__vs"
          >vs</span
        >
        <input
          v-model="draftRight"
          class="topics-mark__field"
          :placeholder="t(`landing.template.slot.${rightSlot}`)"
        />
      </template>
      <input
        v-else
        v-model="draftPrompt"
        class="topics-mark__field"
        :placeholder="t(`landing.template.slot.${leftSlot}`)"
      />
      <button
        type="submit"
        class="topics-mark__icon"
        :aria-label="t('training.addOption')"
      >
        <Check
          :size="14"
          aria-hidden="true"
        />
      </button>
    </form>
    <button
      v-else-if="editable"
      type="button"
      class="topics-mark__add"
      :aria-label="t('training.addOption')"
      @pointerdown.stop
      @click="startDraft"
    >
      <Plus
        :size="14"
        aria-hidden="true"
      />
    </button>
  </div>
  <Teleport to="body">
    <div
      v-if="animOpen"
      ref="animMenuRef"
      class="training-stone-menu topic-anim-menu"
      :style="{ left: `${animX}px`, top: `${animY}px` }"
      @contextmenu.prevent
    >
      <button
        type="button"
        class="training-stone-menu__row"
        @click="addAnim"
      >
        <span><I18nText k="training.builder.animAdd" /></span>
      </button>
    </div>
  </Teleport>
</template>

<style scoped>
.topics-mark {
  display: inline-flex;
  width: max-content;
  max-width: 100%;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid #e7e5e4;
  border-radius: 12px;
  background: #fff;
  box-shadow:
    0 1px 2px rgb(28 25 23 / 0.06),
    0 12px 28px rgb(28 25 23 / 0.14);
  color: #1c1917;
  white-space: normal;
}
.topics-mark:has(.elem-anim) {
  overflow: visible;
}
.topics-mark__head {
  margin: 0;
  padding: 0.42rem 0.75rem;
  border-bottom: 1px solid #e7e5e4;
  background: #fafaf9;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.14em;
}
.topics-mark__empty {
  margin: 0;
  padding: 0.55rem 0.75rem;
  color: #a8a29e;
  font-size: 0.75rem;
}
.topics-mark__option,
.topics-mark__draft {
  display: flex;
  width: auto;
  min-width: 0;
  max-width: 100%;
  align-items: center;
  gap: 0.55rem;
  border: 0;
  border-bottom: 1px solid #f5f5f4;
  background: #fff;
  padding: 0.4rem 0.55rem 0.4rem 0.7rem;
  color: inherit;
  font: inherit;
  font-size: clamp(0.75rem, 2.4cqh, 0.88rem);
  line-height: 1.35;
  text-align: left;
}
.topics-mark__pick {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 0.55rem;
  border: 0;
  background: transparent;
  padding: 0;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: inherit;
}
.topics-mark__option:last-of-type {
  border-bottom: 0;
}
.topics-mark__num {
  display: grid;
  width: 1.25rem;
  height: 1.25rem;
  flex-shrink: 0;
  place-items: center;
  border-radius: 999px;
  background: #f5f5f4;
  color: #44403c;
  font-size: 0.68rem;
  font-weight: 700;
}
.topics-mark__body {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 0.35rem;
}
.topics-mark__key {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.topics-mark__vs {
  flex-shrink: 0;
  color: #a8a29e;
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.04em;
}
.topics-mark__sep {
  width: 1px;
  height: 0.9rem;
  flex-shrink: 0;
  background: #d6d3d1;
}
.topics-mark__tools {
  display: flex;
  flex-shrink: 0;
  gap: 0.05rem;
  margin-left: 0.25rem;
}
.topics-mark__icon,
.topics-mark__add {
  display: grid;
  place-items: center;
  border: 0;
  background: transparent;
  color: #78716c;
  cursor: pointer;
}
.topics-mark__icon {
  width: 1.4rem;
  height: 1.4rem;
  border-radius: 999px;
}
.topics-mark__icon:hover {
  background: #f5f5f4;
  color: #1c1917;
}
.topics-mark__icon.is-ready {
  color: #2563eb;
}
.topics-mark__icon--danger:hover {
  color: #b91c1c;
}
.topics-mark__icon:disabled {
  cursor: default;
  opacity: 0.6;
}
.topics-mark__add {
  width: 100%;
  padding: 0.4rem;
  background: #fafaf9;
}
.topics-mark__add:hover {
  color: #1c1917;
}
.topics-mark__field {
  width: 5.5rem;
  min-width: 0;
  border: 0;
  border-bottom: 1px solid #e7e5e4;
  background: transparent;
  color: inherit;
  font: inherit;
  font-size: 0.8rem;
}
.topics-mark__field:focus {
  border-bottom-color: #1c1917;
  outline: none;
}
.topics-mark__spin {
  animation: topics-mark-spin 0.8s linear infinite;
}
@keyframes topics-mark-spin {
  to {
    transform: rotate(360deg);
  }
}
.topics-mark__option.is-on .topics-mark__num {
  background: #2563eb;
  color: #fff;
}
.topics-mark--live .topics-mark__option {
  cursor: pointer;
}
.topics-mark--live .topics-mark__option:hover {
  background: #fafaf9;
}
.topics-mark__option.is-anim {
  outline: 2px solid #1c1917;
  outline-offset: -2px;
}
.topics-mark__option.is-on {
  background: #eff6ff;
  box-shadow: inset 3px 0 0 #2563eb;
}
.topics-mark__pick:disabled {
  cursor: default;
}
</style>

<script setup lang="ts">
import { computed, shallowRef, useTemplateRef } from 'vue'

import { ChevronDown, ChevronUp, Play, Trash2, X } from '@lucide/vue'

import TrainingAnimGlyph from '@/components/training/TrainingAnimGlyph.vue'
import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { voiceSyncSet } from '@/config/trainingAnimSync'
import {
  type TrainingDiagramReveal,
  diagramRevealOptions,
  diagramRevealPaces,
  readDiagramReveal,
} from '@/config/trainingDiagramReveal'
import {
  TRAINING_ANIM_DURATION_DEFAULT,
  TRAINING_ANIM_EFFECTS,
  TRAINING_ANIM_STARTS,
  TRAINING_NODE_ANIM_EFFECTS,
  type TrainingAnimAdvance,
  type TrainingAnimNode,
  VOICE_ANIM_ID,
  WHOLE_DIAGRAM_ANIM_ID,
  animAdvance,
  animColumnRows,
  animEffectLabelKey,
  animRoster,
  animStart,
  animStartLabelKey,
  nextAnimOrder,
  nodeIdOfAnimKey,
} from '@/config/trainingElementAnims'
import { galleryCardType } from '@/config/trainingGalleryCards'
import type {
  TrainingAnimEffect,
  TrainingAnimStart,
  TrainingCourseStep,
  TrainingOverlayAnim,
} from '@/types/training'

const SPEED_CHOICES = [500, 1000, 1500, 2000]
const CARD_EFFECTS = [
  'none',
  'pulse',
  'zoom',
  'fade',
  'fly',
  'float',
  'teeter',
  'box',
  'ring',
] as const satisfies readonly TrainingAnimEffect[]
const CARD_EFFECT_LABEL: Partial<Record<TrainingAnimEffect, string>> = {
  pulse: 'training.builder.animPulseCard',
  zoom: 'training.builder.animEnlarge',
  teeter: 'training.builder.animSway',
  box: 'training.builder.animHighlight',
  ring: 'training.builder.animRing',
}

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    selectedId?: string | null
    nodes?: readonly TrainingAnimNode[]
    embedded?: boolean
  }>(),
  { selectedId: null, nodes: () => [], embedded: false }
)

const emit = defineEmits<{
  close: []
  select: [id: string | null]
  assign: [value: { id: string; anim: TrainingOverlayAnim | null }]
  reorder: [delta: number]
  place: [value: { id: string; index: number }]
  reveal: [value: { reveal: TrainingDiagramReveal; pace: number }]
  preview: []
  advance: [value: TrainingAnimAdvance]
}>()

const GRAB_PX = 4

const { t } = useLanguage()
const listRef = useTemplateRef<HTMLElement>('animList')
const autoPreview = shallowRef(true)
const dragId = shallowRef('')
const dropAt = shallowRef(-1)
const dragging = shallowRef(false)
let dragPointer = -1
let dragStartY = 0
let swallowClick = false
const rows = computed(() => animRoster(props.step, props.nodes))
const isDiagram = computed(() => props.step.type === 'canvas' || props.step.page_key === 'canvas')
const reveal = computed(() => readDiagramReveal(props.step))
const revealOptions = computed(() => diagramRevealOptions(props.step.diagram_type))
const FIT_DIAGRAMS = new Set([
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
  'mindmap',
  'mind_map',
  'concept_map',
])
const diagramHintKey = computed(() => {
  if (!reveal.value.mode) return 'training.builder.animPickNode'
  if (props.step.diagram_type === 'tree_map') return 'training.builder.animDiagramTreeHint'
  if (FIT_DIAGRAMS.has(props.step.diagram_type || '')) return 'training.builder.animDiagramFitHint'
  return 'training.builder.animDiagramHint'
})
const paceChoices = computed(() => diagramRevealPaces(reveal.value.pace))
const listed = computed(() => {
  let number = 0
  return rows.value.map((row) => {
    if (!row.anim) return { ...row, number: 0 }
    number += 1
    return { ...row, number }
  })
})
const wholeSelected = computed(() => props.selectedId === WHOLE_DIAGRAM_ANIM_ID)
const wholeVisible = computed(
  () => isDiagram.value && (wholeSelected.value || Boolean(reveal.value.mode))
)
const advanceMode = computed(() => animAdvance(props.step))
const voiceOn = computed(() => voiceSyncSet(props.step))
const voiceSelected = computed(() => props.selectedId === VOICE_ANIM_ID)
const column = computed(() => {
  const picked = animColumnRows(listed.value, props.selectedId)
  const shifted = picked.map((row) =>
    row.number
      ? { ...row, slot: row.number - 1, number: row.number + (voiceOn.value ? 1 : 0) }
      : { ...row, slot: undefined }
  )
  const voice = voiceOn.value
    ? [
        {
          id: VOICE_ANIM_ID,
          labelKey: 'training.builder.glassVoiceover',
          detail: clipLine(props.step.voice_line),
          glyph: 'voice' as const,
          anim: null,
          number: 1,
          voice: true,
          slot: undefined,
        },
      ]
    : []
  const rows = [...voice, ...shifted]
  if (!wholeVisible.value) return rows
  return [
    {
      id: WHOLE_DIAGRAM_ANIM_ID,
      labelKey: 'training.builder.animDiagram',
      detail: '',
      glyph: 'diagram' as const,
      anim: null,
      number: 0,
      voice: false,
      slot: undefined,
    },
    ...rows,
  ]
})
const selected = computed(() => rows.value.find((row) => row.id === props.selectedId) || null)
const effect = computed(() => selected.value?.anim?.effect || 'none')
const duration = computed(() => selected.value?.anim?.duration ?? TRAINING_ANIM_DURATION_DEFAULT)
const speedChoices = computed(() => {
  const current = duration.value
  if (SPEED_CHOICES.includes(current)) return SPEED_CHOICES
  return [...SPEED_CHOICES, current].sort((left, right) => left - right)
})
const animatedIndex = computed(() =>
  rows.value.filter((row) => row.anim).findIndex((row) => row.id === props.selectedId)
)
const canEarlier = computed(() => animatedIndex.value > 0)
const canLater = computed(() => {
  const count = rows.value.filter((row) => row.anim).length
  return animatedIndex.value >= 0 && animatedIndex.value < count - 1
})
const canPreview = computed(() => rows.value.some((row) => row.anim) || Boolean(reveal.value.mode))
const animatedCount = computed(() => listed.value.filter((row) => row.number > 0).length)
const revealSelect = computed(() =>
  revealOptions.value.map((item) => ({
    value: item.value,
    label: t(item.labelKey),
    labelKey: item.labelKey,
  }))
)
const paceSelect = computed(() =>
  paceChoices.value.map((ms) => ({ value: String(ms), label: seconds(ms) }))
)
const selectedNodeId = computed(() => (props.selectedId ? nodeIdOfAnimKey(props.selectedId) : null))
const selectedIsCard = computed(() =>
  Boolean(selectedNodeId.value && galleryCardType(selectedNodeId.value))
)
const selectedIsChrome = computed(() => Boolean(props.selectedId?.startsWith('chrome:')))
const selectedIsNode = computed(() => Boolean(selectedNodeId.value))
const effectChoices = computed<readonly TrainingAnimEffect[]>(() => {
  if (selectedIsCard.value || selectedIsChrome.value) return CARD_EFFECTS
  return selectedIsNode.value ? TRAINING_NODE_ANIM_EFFECTS : TRAINING_ANIM_EFFECTS
})
const effectSelect = computed(() =>
  effectChoices.value.map((item) => {
    const labelKey =
      ((selectedIsCard.value || selectedIsChrome.value) && CARD_EFFECT_LABEL[item]) ||
      animEffectLabelKey(item)
    return {
      value: item,
      label: t(labelKey),
      labelKey,
      swatch: item,
    }
  })
)
const start = computed(() => animStart(selected.value?.anim))
const startSelect = computed(() =>
  TRAINING_ANIM_STARTS.map((item) => ({
    value: item,
    label: t(animStartLabelKey(item)),
    labelKey: animStartLabelKey(item),
  }))
)
const speedSelect = computed(() =>
  speedChoices.value.map((ms) => ({ value: String(ms), label: seconds(ms) }))
)

function assign(next: TrainingOverlayAnim | null): void {
  const id = props.selectedId
  if (!id) return
  emit('assign', { id, anim: next })
  if (autoPreview.value && (next || canPreview.value)) emit('preview')
}

function pick(next: TrainingAnimEffect): void {
  if (next === 'none') {
    assign(null)
    return
  }
  const current = selected.value?.anim
  assign(
    current
      ? { ...current, effect: next }
      : {
          effect: next,
          duration: TRAINING_ANIM_DURATION_DEFAULT,
          order: nextAnimOrder(props.step),
        }
  )
}

function onEffect(value: string): void {
  const next = effectChoices.value.find((item) => item === value)
  if (next) pick(next)
}

function onStart(value: string): void {
  const anim = selected.value?.anim
  const next = TRAINING_ANIM_STARTS.find((item): item is TrainingAnimStart => item === value)
  if (!anim || !next) return
  const rest: TrainingOverlayAnim = { ...anim }
  delete rest.start
  assign(next === 'after' ? rest : { ...rest, start: next })
}

function onSpeed(value: string): void {
  const anim = selected.value?.anim
  if (anim) assign({ ...anim, duration: Number(value) })
}

function setReveal(mode: TrainingDiagramReveal, pace: number): void {
  emit('reveal', { reveal: mode, pace })
  if (autoPreview.value && mode) emit('preview')
}

function onReveal(value: string): void {
  const next = revealOptions.value.find((item) => item.value === value)
  if (next) setReveal(next.value, reveal.value.pace)
}

function onPace(value: string): void {
  if (reveal.value.mode) setReveal(reveal.value.mode, Number(value))
}

function clipLine(value: string | null | undefined): string {
  return (value || '').replace(/\s+/g, ' ').trim().slice(0, 16)
}

function setAdvance(next: TrainingAnimAdvance): void {
  if (next !== advanceMode.value) emit('advance', next)
}

function effectLabel(row: { id: string; anim: TrainingOverlayAnim | null }): string {
  if (row.id === VOICE_ANIM_ID) return 'training.builder.voiceSyncShort'
  if (row.id === WHOLE_DIAGRAM_ANIM_ID) {
    const option = revealOptions.value.find((item) => item.value === reveal.value.mode)
    return option?.labelKey || 'training.builder.animNone'
  }
  const effect = row.anim?.effect || 'none'
  const nodeId = nodeIdOfAnimKey(row.id)
  if ((nodeId && galleryCardType(nodeId)) || row.id.startsWith('chrome:')) {
    return CARD_EFFECT_LABEL[effect] || animEffectLabelKey(effect)
  }
  return animEffectLabelKey(effect)
}

function seconds(ms: number): string {
  return `${(ms / 1000).toFixed(2)}s`
}

function dropIndexAt(clientY: number): number {
  const root = listRef.value
  if (!root) return -1
  const nodes = root.querySelectorAll<HTMLElement>('[data-order]')
  for (let index = 0; index < nodes.length; index += 1) {
    const node = nodes[index]
    if (!node) continue
    const box = node.getBoundingClientRect()
    if (clientY < box.top + box.height / 2) return index
  }
  return nodes.length
}

function onGrab(
  row: { id: string; anim: TrainingOverlayAnim | null; voice?: boolean },
  event: PointerEvent
): void {
  if (row.voice || !row.anim || !row.id || event.button !== 0) return
  swallowClick = false
  dragId.value = row.id
  dropAt.value = -1
  dragging.value = false
  dragPointer = event.pointerId
  dragStartY = event.clientY
  const current = event.currentTarget
  if (current instanceof HTMLElement) current.setPointerCapture(event.pointerId)
  emit('select', row.id)
}

function onGrabMove(event: PointerEvent): void {
  if (event.pointerId !== dragPointer || !dragId.value) return
  if (!dragging.value && Math.abs(event.clientY - dragStartY) < GRAB_PX) return
  dragging.value = true
  dropAt.value = dropIndexAt(event.clientY)
}

function onGrabEnd(event: PointerEvent): void {
  if (event.pointerId !== dragPointer) return
  const id = dragId.value
  const index = dropAt.value
  const didDrag = dragging.value
  dragPointer = -1
  dragId.value = ''
  dropAt.value = -1
  dragging.value = false
  if (!didDrag || !id || index < 0) return
  swallowClick = true
  emit('place', { id, index })
}

function canRemove(row: {
  id: string
  anim: TrainingOverlayAnim | null
  voice?: boolean
}): boolean {
  if (row.voice) return false
  if (row.anim) return true
  return row.id === WHOLE_DIAGRAM_ANIM_ID && Boolean(reveal.value.mode)
}

function removeRow(id: string): void {
  if (id === WHOLE_DIAGRAM_ANIM_ID) {
    emit('reveal', { reveal: '', pace: reveal.value.pace })
  } else {
    emit('assign', { id, anim: null })
  }
  if (props.selectedId === id) emit('select', null)
}

function onRowClick(id: string): void {
  if (swallowClick) {
    swallowClick = false
    return
  }
  emit('select', id)
}
</script>

<template>
  <aside
    class="anim-column"
    :class="{ 'is-embedded': embedded }"
  >
    <header
      v-if="!embedded"
      class="anim-column__head"
    >
      <h2 class="anim-column__title">
        <I18nText
          primary-only
          k="training.builder.animPane"
        />
      </h2>
      <button
        type="button"
        class="anim-column__icon"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X
          :size="14"
          aria-hidden="true"
        />
      </button>
    </header>
    <div
      v-if="voiceSelected"
      class="anim-column__settings"
    >
      <p class="anim-column__hint">
        <I18nText
          primary-only
          k="training.builder.animVoiceHint"
        />
      </p>
    </div>
    <div
      v-else-if="wholeSelected && isDiagram"
      class="anim-column__settings anim-column__settings--diagram"
    >
      <label class="anim-column__field">
        <span class="anim-column__label">
          <I18nText
            primary-only
            k="training.builder.animDiagram"
          />
        </span>
        <TrainingStoneSelect
          :model-value="reveal.mode"
          :options="revealSelect"
          :aria-label="t('training.builder.animDiagram')"
          @change="onReveal"
        />
      </label>
      <label class="anim-column__field">
        <span class="anim-column__label">
          <I18nText
            primary-only
            k="training.builder.glassPace"
          />
        </span>
        <TrainingStoneSelect
          :model-value="String(reveal.pace)"
          :options="paceSelect"
          :disabled="!reveal.mode"
          :aria-label="t('training.builder.glassPace')"
          @change="onPace"
        />
      </label>
      <p class="anim-column__hint">
        <I18nText
          primary-only
          :k="diagramHintKey"
        />
      </p>
    </div>
    <div
      v-else
      class="anim-column__settings"
    >
      <label class="anim-column__field">
        <span class="anim-column__label">
          <I18nText
            primary-only
            k="training.builder.animModify"
          />
        </span>
        <TrainingStoneSelect
          :model-value="selected ? effect : ''"
          :options="effectSelect"
          :disabled="!selected"
          :placeholder="t('training.builder.animModify')"
          :aria-label="t('training.builder.animModify')"
          @change="onEffect"
        />
      </label>
      <label class="anim-column__field">
        <span class="anim-column__label">
          <I18nText
            primary-only
            k="training.builder.animStart"
          />
        </span>
        <TrainingStoneSelect
          :model-value="selected?.anim ? start : ''"
          :options="startSelect"
          :disabled="!selected?.anim"
          :placeholder="t('training.builder.animStart')"
          :aria-label="t('training.builder.animStart')"
          @change="onStart"
        />
      </label>
      <label class="anim-column__field">
        <span class="anim-column__label">
          <I18nText
            primary-only
            k="training.builder.transitionSpeed"
          />
        </span>
        <TrainingStoneSelect
          :model-value="selected?.anim ? String(duration) : ''"
          :options="speedSelect"
          :disabled="!selected?.anim"
          :placeholder="t('training.builder.transitionSpeed')"
          :aria-label="t('training.builder.transitionSpeed')"
          @change="onSpeed"
        />
      </label>
    </div>
    <div
      ref="animList"
      class="anim-column__list"
      role="listbox"
      :aria-label="t('training.builder.animObjects')"
    >
      <p
        v-if="!column.length"
        class="anim-column__empty"
      >
        <I18nText
          primary-only
          k="training.builder.animEmpty"
        />
      </p>
      <div
        v-for="row in column"
        :key="row.id"
        class="anim-column__row"
        tabindex="0"
        :class="{
          'is-on': row.id === selectedId,
          'is-sortable': Boolean(row.anim),
          'is-drag': dragId === row.id && dragging,
          'is-before': dragging && row.slot != null && dropAt === row.slot,
          'is-after':
            dragging &&
            row.slot != null &&
            dropAt === animatedCount &&
            row.slot === animatedCount - 1,
        }"
        :data-order="row.slot"
        role="option"
        :aria-selected="row.id === selectedId"
        @pointerdown="onGrab(row, $event)"
        @pointermove="onGrabMove"
        @pointerup="onGrabEnd"
        @pointercancel="onGrabEnd"
        @click="onRowClick(row.id)"
        @keydown.enter.prevent="onRowClick(row.id)"
      >
        <span
          class="anim-column__num"
          :class="{ 'is-idle': !row.number }"
          >{{ row.number || '' }}</span
        >
        <TrainingAnimGlyph :glyph="row.glyph" />
        <span class="anim-column__name">
          <span
            class="anim-column__kind"
            :class="{ 'is-primary': !row.detail }"
          >
            <I18nText
              primary-only
              :k="row.labelKey"
            />
          </span>
          <span
            v-if="row.detail"
            class="anim-column__detail"
            >{{ row.detail }}</span
          >
        </span>
        <span class="anim-column__effect">
          <span
            v-if="row.anim?.start === 'click'"
            class="anim-column__click"
            ><I18nText k="training.builder.animStartClick" /> ·
          </span>
          <I18nText
            primary-only
            :k="effectLabel(row)"
          />
        </span>
        <span class="anim-column__remove-slot">
          <button
            v-if="canRemove(row)"
            type="button"
            class="anim-column__remove"
            :aria-label="t('common.delete')"
            @pointerdown.stop
            @click.stop="removeRow(row.id)"
          >
            <Trash2
              :size="13"
              aria-hidden="true"
            />
          </button>
        </span>
      </div>
    </div>
    <footer class="anim-column__foot">
      <div class="anim-column__reorder">
        <span class="anim-column__label">
          <I18nText
            primary-only
            k="training.builder.animReorder"
          />
        </span>
        <span class="anim-column__nudge">
          <button
            type="button"
            class="anim-column__icon"
            :disabled="!canEarlier"
            :aria-label="t('training.builder.animEarlier')"
            @click="emit('reorder', -1)"
          >
            <ChevronUp
              :size="14"
              aria-hidden="true"
            />
          </button>
          <button
            type="button"
            class="anim-column__icon"
            :disabled="!canLater"
            :aria-label="t('training.builder.animLater')"
            @click="emit('reorder', 1)"
          >
            <ChevronDown
              :size="14"
              aria-hidden="true"
            />
          </button>
        </span>
      </div>
      <button
        type="button"
        class="anim-column__play"
        :disabled="!canPreview"
        @click="emit('preview')"
      >
        <Play
          :size="13"
          aria-hidden="true"
        />
        <I18nText
          primary-only
          k="training.builder.animPlay"
        />
      </button>
      <label class="anim-column__auto">
        <input
          v-model="autoPreview"
          type="checkbox"
        />
        <I18nText
          primary-only
          k="training.builder.animAuto"
        />
      </label>
      <div
        class="anim-column__advance"
        role="group"
        :aria-label="t('training.builder.animAdvanceAuto')"
      >
        <button
          type="button"
          :class="{ 'is-on': advanceMode === 'auto' }"
          @click="setAdvance('auto')"
        >
          <I18nText
            primary-only
            k="training.builder.animAdvanceAuto"
          />
        </button>
        <button
          type="button"
          :class="{ 'is-on': advanceMode === 'click' }"
          @click="setAdvance('click')"
        >
          <I18nText
            primary-only
            k="training.builder.animAdvanceClick"
          />
        </button>
      </div>
    </footer>
  </aside>
</template>

<style scoped src="./trainingAnimPane.css"></style>

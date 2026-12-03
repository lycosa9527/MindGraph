<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import TrainingInsertImage from '@/components/training/TrainingInsertImage.vue'
import TrainingInsertShape from '@/components/training/TrainingInsertShape.vue'
import TrainingInsertTable from '@/components/training/TrainingInsertTable.vue'
import TrainingMarkClose from '@/components/training/TrainingMarkClose.vue'
import TrainingMarkContextMenu from '@/components/training/TrainingMarkContextMenu.vue'
import TrainingSpotlightLayer from '@/components/training/TrainingSpotlightLayer.vue'
import TrainingTextBubble from '@/components/training/TrainingTextBubble.vue'
import TrainingTopicsMark from '@/components/training/TrainingTopicsMark.vue'
import { requestTrainingTopicApply } from '@/composables/training/trainingCommands'
import { trainingDialogHostNear } from '@/composables/training/trainingInlineHost'
import { stepUsesDualTopics } from '@/composables/training/trainingTopicOptions'
import { useStepMarkEditor } from '@/composables/training/useStepMarkEditor'
import { elementAnimStyle } from '@/config/trainingElementAnims'
import type { TrainingElementMotion } from '@/config/trainingElementAnims'
import { emojiFontSize } from '@/config/trainingInsert'
import {
  TRAINING_ARROW_COLORS,
  trainingArrowHex,
  trainingArrowLine,
} from '@/config/trainingMarkPalettes'
import { roleWidth, trainingRoleMarkSrc } from '@/config/trainingRoles'
import {
  bumpTextBubbleFont,
  fitTextBubbleHeight,
  setTextBubbleAlign,
  setTextBubbleInk,
  setTextBubbleStroke,
  toggleTextBubbleBold,
  toggleTextBubbleItalic,
} from '@/config/trainingTextBubbles'
import { type TextFormatPatch, applyTextFormat } from '@/config/trainingTextFormat'
import type {
  TrainingCourseStep,
  TrainingStepOverlay,
  TrainingTextAlign,
  TrainingTopicOption,
} from '@/types/training'

const props = defineProps<{
  overlays: TrainingStepOverlay[]
  editable?: boolean
  selectable?: boolean
  remoteRoles?: boolean
  stillRoles?: boolean
  portaled?: boolean
  step?: TrainingCourseStep
  selectedId?: string | null
  motions?: Record<string, TrainingElementMotion>
}>()

const emit = defineEmits<{
  awake: []
  select: [id: string]
}>()

const topicOptions = computed(() => props.step?.topic_options || [])
const dualTopics = computed(() => stepUsesDualTopics(props.step))

const rootRef = ref<HTMLElement | null>(null)
const roleHost = computed(() => trainingDialogHostNear(rootRef.value))
const roleTeleport = computed(() => roleHost.value ?? 'body')
const stageBox = ref({ left: 0, top: 0, width: 1, height: 1 })
const markScope = `ar-${Math.random().toString(36).slice(2, 10)}`
const {
  selectedIndex,
  guides,
  marquee,
  menu,
  menuInfo,
  painting,
  isPicked,
  markSelected,
  selectOverlay,
  startDrag,
  moveDrag,
  endDrag,
  removeMark,
  discardMark,
  runCommand,
  openMenu,
} = useStepMarkEditor(
  props,
  rootRef,
  (id) => emit('select', id),
  () => emit('awake')
)

watch(roleHost, () => {
  void nextTick().then(measureStage)
})

watch(
  () => props.motions,
  () => {
    measureStage()
  },
  { flush: 'pre' }
)

function measureStage(): void {
  const el = rootRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  stageBox.value = { left: rect.left, top: rect.top, width: rect.width, height: rect.height }
}

function onStageMove(): void {
  if (props.portaled || roleHost.value) measureStage()
}

onMounted(() => {
  measureStage()
  window.addEventListener('resize', onStageMove)
  window.addEventListener('scroll', onStageMove, true)
})

onUnmounted(() => {
  window.removeEventListener('resize', onStageMove)
  window.removeEventListener('scroll', onStageMove, true)
})

function roleSrc(overlay: TrainingStepOverlay): string {
  if (overlay.src) return overlay.src
  const id = overlay.role || overlay.glyph || ''
  return trainingRoleMarkSrc(id, {
    still: props.stillRoles,
    remote: props.remoteRoles,
  })
}

function roleBox(overlay: TrainingStepOverlay): Record<string, string> {
  const host = roleHost.value
  if (!host && !props.portaled) {
    return {
      left: left(overlay),
      top: top(overlay),
      width: `${roleWidth(overlay)}%`,
    }
  }
  const box = stageBox.value
  const width = (roleWidth(overlay) / 100) * box.width
  const hostRect = host?.getBoundingClientRect()
  const originX = hostRect?.left ?? 0
  const originY = hostRect?.top ?? 0
  return {
    position: host ? 'absolute' : 'fixed',
    left: `${box.left - originX + ((overlay.x ?? 0) / 100) * box.width}px`,
    top: `${box.top - originY + ((overlay.y ?? 0) / 100) * box.height}px`,
    width: `${Math.max(1, width)}px`,
    zIndex: overlay.depth === 'behind' ? '1500' : '8000',
    pointerEvents: props.editable ? 'auto' : 'none',
  }
}

function left(overlay: TrainingStepOverlay): string {
  return `${overlay.x ?? 0}%`
}

function top(overlay: TrainingStepOverlay): string {
  return `${overlay.y ?? 0}%`
}

function motionOf(overlay: TrainingStepOverlay): TrainingElementMotion | null {
  const id = overlay.id
  if (!id) return null
  return props.motions?.[id] || null
}

function motionClass(overlay: TrainingStepOverlay): string {
  const motion = motionOf(overlay)
  if (!motion) return ''
  const flat = overlay.kind === 'arrow' || overlay.kind === 'spotlight'
  const waiting = motion.waiting ? ' elem-anim--waiting' : ''
  return `elem-anim elem-anim--${motion.effect}${flat ? ' elem-anim--flat' : ''}${waiting}`
}

function motionStyle(overlay: TrainingStepOverlay): Record<string, string> | undefined {
  const motion = motionOf(overlay)
  if (!motion) return undefined
  return elementAnimStyle(motion)
}

function arrowMid(overlay: TrainingStepOverlay): Record<string, string> {
  return {
    left: `${((overlay.x ?? 0) + (overlay.x2 ?? 0)) / 2}%`,
    top: `${((overlay.y ?? 0) + (overlay.y2 ?? 0)) / 2}%`,
  }
}

function editText(overlay: TrainingStepOverlay, text: string): void {
  overlay.text = text
  emit('awake')
}

function bumpText(overlay: TrainingStepOverlay, delta: number): void {
  bumpTextBubbleFont(overlay, delta)
  emit('awake')
}

function toggleBold(overlay: TrainingStepOverlay): void {
  toggleTextBubbleBold(overlay)
  emit('awake')
}

function toggleItalic(overlay: TrainingStepOverlay): void {
  toggleTextBubbleItalic(overlay)
  emit('awake')
}

function alignText(overlay: TrainingStepOverlay, align: TrainingTextAlign): void {
  setTextBubbleAlign(overlay, align)
  emit('awake')
}

function setInk(overlay: TrainingStepOverlay, color: string): void {
  setTextBubbleInk(overlay, color)
  emit('awake')
}

function setStroke(overlay: TrainingStepOverlay, color: string): void {
  setTextBubbleStroke(overlay, color)
  emit('awake')
}

function formatText(overlay: TrainingStepOverlay, patch: TextFormatPatch): void {
  applyTextFormat(overlay, patch)
  emit('awake')
}

function patchMark(overlay: TrainingStepOverlay, patch: Partial<TrainingStepOverlay>): void {
  Object.assign(overlay, patch)
  emit('awake')
}

function fitText(overlay: TrainingStepOverlay, height: number): void {
  if (fitTextBubbleHeight(overlay, height)) emit('awake')
}

function guideStyle(axis: 'x' | 'y', at: number): Record<string, string> {
  return axis === 'x' ? { left: `${at}%` } : { top: `${at}%` }
}

function marqueeStyle(box: NonNullable<typeof marquee.value>): Record<string, string> {
  return {
    left: `${box.left}%`,
    top: `${box.top}%`,
    width: `${box.right - box.left}%`,
    height: `${box.bottom - box.top}%`,
  }
}

async function pickTopic(overlay: TrainingStepOverlay, option: TrainingTopicOption): Promise<void> {
  if (!props.selectable) return
  overlay.text = option.id
  emit('awake')
  await nextTick()
  requestTrainingTopicApply(option)
}

function markerId(overlay: TrainingStepOverlay): string {
  return `${markScope}-${overlay.color || 'red'}`
}

function strokeWidth(overlay: TrainingStepOverlay): number {
  return trainingArrowLine(overlay.line) === 'thick' ? 2.6 : 1.4
}

function dashArray(overlay: TrainingStepOverlay): string | undefined {
  return trainingArrowLine(overlay.line) === 'dashed' ? '3.2 2.4' : undefined
}
</script>

<template>
  <div
    ref="rootRef"
    class="step-marks"
    :class="{ 'step-marks--editable': editable, 'step-marks--painting': editable && painting }"
    @pointermove="moveDrag"
    @pointerup="endDrag"
    @pointercancel="endDrag"
  >
    <TrainingSpotlightLayer
      :overlays="overlays"
      :editable="editable"
      :selected-index="selectedIndex"
      :motions="motions"
      @select="selectOverlay"
      @remove="removeMark"
    />
    <svg
      class="step-marks__svg"
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
    >
      <defs>
        <marker
          v-for="swatch in TRAINING_ARROW_COLORS"
          :id="`${markScope}-${swatch.key}`"
          :key="swatch.key"
          markerWidth="6"
          markerHeight="6"
          refX="5"
          refY="3"
          orient="auto"
        >
          <path
            d="M0,0 L6,3 L0,6 Z"
            :fill="swatch.hex"
          />
        </marker>
      </defs>
      <template
        v-for="(overlay, index) in overlays"
        :key="`arrow-${index}`"
      >
        <line
          v-if="overlay.kind === 'arrow'"
          :class="['step-marks__hit', { 'is-picked': isPicked(index) }, motionClass(overlay)]"
          :style="motionStyle(overlay)"
          :x1="overlay.x"
          :y1="overlay.y"
          :x2="overlay.x2"
          :y2="overlay.y2"
          :stroke="trainingArrowHex(overlay.color)"
          :stroke-width="strokeWidth(overlay)"
          :stroke-dasharray="dashArray(overlay)"
          stroke-linecap="round"
          :marker-end="`url(#${markerId(overlay)})`"
          @pointerdown="startDrag(index, $event, 'body')"
          @contextmenu="openMenu(index, $event)"
        />
      </template>
    </svg>
    <template
      v-for="(overlay, index) in overlays"
      :key="`label-${index}`"
    >
      <TrainingTextBubble
        v-if="overlay.kind === 'text'"
        :class="[{ 'mark-picked': isPicked(index) }, motionClass(overlay)]"
        :style="motionStyle(overlay)"
        :overlay="overlay"
        :editable="editable"
        :selected="Boolean(editable && selectedIndex === index)"
        :slide-number="(step?.position ?? 0) + 1"
        @select="markSelected(index)"
        @edit="editText(overlay, $event)"
        @bump-font="bumpText(overlay, $event)"
        @toggle-bold="toggleBold(overlay)"
        @toggle-italic="toggleItalic(overlay)"
        @align="alignText(overlay, $event)"
        @ink="setInk(overlay, $event)"
        @stroke="setStroke(overlay, $event)"
        @format="formatText(overlay, $event)"
        @fit="fitText(overlay, $event)"
        @close="removeMark(overlay)"
        @discard="discardMark(overlay)"
        @rotate="startDrag(index, $event, 'rotate')"
        @contextmenu="openMenu(index, $event)"
        @drag="startDrag(index, $event)"
        @resize="(event, edge) => startDrag(index, event, `box-${edge}`)"
      />
      <TrainingInsertShape
        v-else-if="overlay.kind === 'shape'"
        :class="[{ 'mark-picked': isPicked(index) }, motionClass(overlay)]"
        :style="motionStyle(overlay)"
        :overlay="overlay"
        :editable="editable"
        :selected="Boolean(editable && selectedIndex === index)"
        @drag="startDrag(index, $event)"
        @resize="(event, edge) => startDrag(index, event, `box-${edge}`)"
        @adjust="startDrag(index, $event, 'shape-radius')"
        @rotate="startDrag(index, $event, 'rotate')"
        @contextmenu="openMenu(index, $event)"
        @change="patchMark(overlay, $event)"
        @close="removeMark(overlay)"
      />
      <TrainingInsertTable
        v-else-if="overlay.kind === 'table'"
        :class="[{ 'mark-picked': isPicked(index) }, motionClass(overlay)]"
        :style="motionStyle(overlay)"
        :overlay="overlay"
        :editable="editable"
        :selected="Boolean(editable && selectedIndex === index)"
        @select="markSelected(index)"
        @drag="startDrag(index, $event)"
        @resize="(event, edge) => startDrag(index, event, `box-${edge}`)"
        @edit="editText(overlay, $event)"
        @change="patchMark(overlay, $event)"
        @close="removeMark(overlay)"
        @rotate="startDrag(index, $event, 'rotate')"
        @contextmenu="openMenu(index, $event)"
      />
      <TrainingInsertImage
        v-else-if="overlay.kind === 'image'"
        :class="[{ 'mark-picked': isPicked(index) }, motionClass(overlay)]"
        :style="motionStyle(overlay)"
        :overlay="overlay"
        :editable="editable"
        :selected="Boolean(editable && selectedIndex === index)"
        @drag="startDrag(index, $event)"
        @resize="(event, edge) => startDrag(index, event, `box-${edge}`)"
        @crop="(event, edge) => startDrag(index, event, `crop-${edge}`)"
        @change="patchMark(overlay, $event)"
        @close="removeMark(overlay)"
        @rotate="startDrag(index, $event, 'rotate')"
        @contextmenu="openMenu(index, $event)"
      />
      <span
        v-else-if="overlay.kind === 'emoji'"
        class="step-marks__label step-marks__emoji"
        :class="[
          { 'is-selected': editable && selectedIndex === index, 'is-picked': isPicked(index) },
          motionClass(overlay),
        ]"
        :style="{
          left: left(overlay),
          top: top(overlay),
          fontSize: emojiFontSize(overlay),
          ...motionStyle(overlay),
        }"
        @pointerdown="startDrag(index, $event)"
        @contextmenu="openMenu(index, $event)"
      >
        {{ overlay.glyph }}
        <span
          v-if="editable"
          class="step-marks__emoji-handle"
          @pointerdown="startDrag(index, $event, 'emoji-size')"
        />
        <TrainingMarkClose
          v-if="editable && selectedIndex === index"
          @close="removeMark(overlay)"
        />
      </span>
      <Teleport
        v-else-if="overlay.kind === 'role'"
        :to="roleTeleport"
        :disabled="!roleHost"
      >
        <div
          class="step-marks__label step-marks__role"
          :class="[
            { 'is-selected': editable && selectedIndex === index, 'is-picked': isPicked(index) },
            motionClass(overlay),
          ]"
          :style="{ ...roleBox(overlay), ...motionStyle(overlay) }"
          @pointerdown="startDrag(index, $event)"
          @contextmenu="openMenu(index, $event)"
          @pointermove="moveDrag"
          @pointerup="endDrag"
          @pointercancel="endDrag"
        >
          <img
            class="step-marks__role-img"
            :src="roleSrc(overlay)"
            alt=""
          />
          <span
            v-if="editable"
            class="step-marks__role-handle"
            @pointerdown="startDrag(index, $event, 'role-size')"
          />
          <TrainingMarkClose
            v-if="editable && selectedIndex === index"
            @close="removeMark(overlay)"
          />
        </div>
      </Teleport>
      <div
        v-else-if="overlay.kind === 'topics'"
        class="step-marks__label step-marks__topics"
        :class="[{ 'is-static': !selectable }, motionClass(overlay)]"
        :style="{ left: left(overlay), top: top(overlay), ...motionStyle(overlay) }"
        @pointerdown="startDrag(index, $event)"
      >
        <TrainingTopicsMark
          :options="topicOptions"
          :dual="dualTopics"
          :selected-id="overlay.text"
          :selectable="Boolean(selectable)"
          @pick="pickTopic(overlay, $event)"
        />
      </div>
      <template v-else-if="overlay.kind === 'arrow' && editable">
        <span
          class="step-marks__knob"
          :style="{ left: left(overlay), top: top(overlay) }"
          @pointerdown="startDrag(index, $event, 'start')"
        />
        <span
          class="step-marks__knob"
          :style="{ left: `${overlay.x2 ?? 0}%`, top: `${overlay.y2 ?? 0}%` }"
          @pointerdown="startDrag(index, $event, 'end')"
        />
        <TrainingMarkClose
          v-if="selectedIndex === index"
          anchor="point"
          :style="arrowMid(overlay)"
          @close="removeMark(overlay)"
        />
      </template>
    </template>
    <span
      v-for="guide in guides"
      :key="`${guide.axis}-${guide.at}`"
      class="step-marks__guide"
      :class="`step-marks__guide--${guide.axis}`"
      :style="guideStyle(guide.axis, guide.at)"
    />
    <span
      v-if="marquee"
      class="step-marks__marquee"
      :style="marqueeStyle(marquee)"
    />
    <TrainingMarkContextMenu
      v-if="menu"
      :x="menu.x"
      :y="menu.y"
      :count="menuInfo.count"
      :grouped="menuInfo.grouped"
      :can-paste="menuInfo.canPaste"
      :can-paint="menuInfo.canPaint"
      @command="runCommand"
      @close="menu = null"
    />
  </div>
</template>

<style scoped src="./trainingStepMarks.css"></style>

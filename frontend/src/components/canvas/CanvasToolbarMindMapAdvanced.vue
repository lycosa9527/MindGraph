<script setup lang="ts">
/**
 * Mind-map v2 Advanced ribbon: diagram-wide wrap, padding, gaps, and stroke.
 * Each knob is a button; click opens a slider.
 */
import { computed, ref } from 'vue'

import { ElPopover, ElSlider } from 'element-plus'

import { ChevronDown, RotateCcw } from '@lucide/vue'

import MmToolbarLabel from '@/components/canvas/MmToolbarLabel.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  MIND_MAP_LAYOUT_LIMITS,
  type MindMapLayoutKnob,
  resolveMindMapLayout,
} from '@/config/mindMapLayoutOverrides'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'

const diagramStore = useDiagramSession()
const { t } = useLanguage()

const KNOBS: { key: MindMapLayoutKnob; labelKey: string; hintKey: string }[] = [
  {
    key: 'branchWrap',
    labelKey: 'canvas.ribbon.layoutBranchWrap',
    hintKey: 'canvas.ribbon.layoutBranchWrapHint',
  },
  {
    key: 'topicWrap',
    labelKey: 'canvas.ribbon.layoutTopicWrap',
    hintKey: 'canvas.ribbon.layoutTopicWrapHint',
  },
  {
    key: 'minWidth',
    labelKey: 'canvas.ribbon.layoutMinWidth',
    hintKey: 'canvas.ribbon.layoutMinWidthHint',
  },
  {
    key: 'paddingX',
    labelKey: 'canvas.ribbon.layoutPaddingX',
    hintKey: 'canvas.ribbon.layoutPaddingXHint',
  },
  {
    key: 'paddingY',
    labelKey: 'canvas.ribbon.layoutPaddingY',
    hintKey: 'canvas.ribbon.layoutPaddingYHint',
  },
  {
    key: 'siblingGap',
    labelKey: 'canvas.ribbon.layoutSiblingGap',
    hintKey: 'canvas.ribbon.layoutSiblingGapHint',
  },
  {
    key: 'branchGap',
    labelKey: 'canvas.ribbon.layoutBranchGap',
    hintKey: 'canvas.ribbon.layoutBranchGapHint',
  },
  {
    key: 'rankSeparation',
    labelKey: 'canvas.ribbon.layoutRank',
    hintKey: 'canvas.ribbon.layoutRankHint',
  },
  {
    key: 'edgeStrokeWidth',
    labelKey: 'canvas.ribbon.layoutStroke',
    hintKey: 'canvas.ribbon.layoutStrokeHint',
  },
]

const layout = computed(() => resolveMindMapLayout(diagramStore.data?._mindmap_layout))
const readOnly = computed(() => isDiagramPresentationReadOnly(diagramStore))
const canReset = computed(() => diagramStore.data?._mindmap_layout != null)
const openKnob = ref<MindMapLayoutKnob | null>(null)
const openStartValue = ref(0)

function knobValue(key: MindMapLayoutKnob): number {
  return layout.value[key]
}

function sliderNumber(value: number | number[]): number {
  return Array.isArray(value) ? (value[0] ?? 0) : value
}

function commitOpenKnob(): void {
  const key = openKnob.value
  if (!key) return
  const next = knobValue(key)
  if (next !== openStartValue.value) {
    diagramStore.setMindMapLayoutKnob(key, next)
  }
  openKnob.value = null
}

function setKnobOpen(key: MindMapLayoutKnob, visible: boolean): void {
  if (visible) {
    if (readOnly.value) return
    if (openKnob.value && openKnob.value !== key) {
      commitOpenKnob()
    }
    openKnob.value = key
    openStartValue.value = knobValue(key)
    return
  }
  if (openKnob.value !== key) return
  commitOpenKnob()
}

function previewKnob(key: MindMapLayoutKnob, value: number | number[]): void {
  if (readOnly.value) return
  const next = sliderNumber(value)
  if (next === knobValue(key)) return
  diagramStore.setMindMapLayoutKnob(key, next, { recordHistory: false })
}

function resetLayout(): void {
  if (readOnly.value || !canReset.value) return
  openKnob.value = null
  diagramStore.applyMindMapLayout(null)
}
</script>

<template>
  <div
    class="mm-advanced"
    data-testid="mindmap-ribbon-advanced"
  >
    <I18nTooltip
      k="canvas.ribbon.layoutResetHint"
      placement="bottom"
    >
      <button
        type="button"
        class="mm-btn"
        data-testid="mindmap-ribbon-layout-reset"
        :disabled="readOnly || !canReset"
        @click="resetLayout"
      >
        <RotateCcw :size="14" />
        <MmToolbarLabel k="canvas.ribbon.layoutReset" />
      </button>
    </I18nTooltip>
    <ElPopover
      v-for="knob in KNOBS"
      :key="knob.key"
      :visible="openKnob === knob.key"
      trigger="click"
      placement="bottom"
      :width="168"
      :offset="6"
      :disabled="readOnly"
      popper-class="mm-toolbar-popper mm-toolbar-popper--layout"
      @update:visible="setKnobOpen(knob.key, $event)"
    >
      <template #reference>
        <span class="inline-flex shrink-0">
          <I18nTooltip
            :k="knob.hintKey"
            placement="bottom"
            :disabled="openKnob === knob.key"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{ 'is-active': openKnob === knob.key }"
              :disabled="readOnly"
              :data-testid="`mindmap-ribbon-layout-${knob.key}`"
              :aria-label="`${t(knob.labelKey)} ${knobValue(knob.key)}`"
              :aria-expanded="openKnob === knob.key"
            >
              <MmToolbarLabel
                class="mm-btn__label"
                :k="knob.labelKey"
              />
              <span class="mm-advanced__value">{{ knobValue(knob.key) }}</span>
              <ChevronDown
                :size="12"
                class="mm-btn__chevron"
              />
            </button>
          </I18nTooltip>
        </span>
      </template>
      <div class="mm-advanced-slider">
        <MmToolbarLabel
          class="mm-advanced-slider__label"
          :k="knob.labelKey"
        />
        <div class="mm-advanced-slider__row">
          <ElSlider
            :model-value="knobValue(knob.key)"
            :min="MIND_MAP_LAYOUT_LIMITS[knob.key].min"
            :max="MIND_MAP_LAYOUT_LIMITS[knob.key].max"
            :step="1"
            :disabled="readOnly"
            :show-tooltip="false"
            @update:model-value="previewKnob(knob.key, $event)"
            @input="previewKnob(knob.key, $event)"
          />
          <span class="mm-advanced-slider__value">{{ knobValue(knob.key) }}</span>
        </div>
      </div>
    </ElPopover>
  </div>
</template>

<style scoped>
.mm-advanced {
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 2px;
  min-width: 0;
}

.mm-advanced__value {
  min-width: 1.5rem;
  font-variant-numeric: tabular-nums;
  color: #111827;
}

.mm-advanced-slider {
  --el-slider-main-bg-color: var(--swiss-ink, #1c1917);
  --el-slider-runway-bg-color: var(--swiss-border, #e7e5e4);
  --el-slider-stop-bg-color: var(--swiss-border-strong, #d6d3d1);
  --el-slider-disabled-color: #a8a29e;
  --el-slider-border-radius: 999px;
  --el-slider-height: 3px;
  --el-slider-button-size: 12px;
  --el-slider-button-wrapper-size: 16px;
  --el-slider-button-wrapper-offset: -6px;

  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.mm-advanced-slider__label {
  font-size: 11px;
  line-height: 1.2;
  color: var(--swiss-muted, #78716c);
}

.mm-advanced-slider__row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.mm-advanced-slider__row :deep(.el-slider) {
  flex: 1;
  min-width: 0;
  height: 16px;
}

.mm-advanced-slider__row :deep(.el-slider__runway) {
  height: 3px;
  margin: 6px 0;
  border-radius: 999px;
  background: var(--swiss-border, #e7e5e4);
}

.mm-advanced-slider__row :deep(.el-slider__bar) {
  height: 3px;
  border-radius: 999px;
  background: var(--swiss-ink, #1c1917);
}

.mm-advanced-slider__row :deep(.el-slider__button-wrapper) {
  top: -6px;
  width: 16px;
  height: 16px;
}

.mm-advanced-slider__row :deep(.el-slider__button) {
  width: 12px;
  height: 12px;
  border: 1.5px solid var(--swiss-ink, #1c1917);
  background: #fff;
  box-shadow: none;
}

.mm-advanced-slider__row :deep(.el-slider__button:hover),
.mm-advanced-slider__row :deep(.el-slider__button.hover),
.mm-advanced-slider__row :deep(.el-slider__button.dragging) {
  transform: scale(1.08);
}

.mm-advanced-slider__value {
  min-width: 22px;
  text-align: right;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  color: var(--swiss-ink, #1c1917);
}

.dark .mm-advanced-slider {
  --el-slider-main-bg-color: #f5f5f4;
  --el-slider-runway-bg-color: #57534e;
}

.dark .mm-advanced-slider__label {
  color: #a8a29e;
}

.dark .mm-advanced-slider__row :deep(.el-slider__runway) {
  background: #57534e;
}

.dark .mm-advanced-slider__row :deep(.el-slider__bar) {
  background: #f5f5f4;
}

.dark .mm-advanced-slider__row :deep(.el-slider__button) {
  border-color: #f5f5f4;
  background: #292524;
}

.dark .mm-advanced-slider__value {
  color: #f5f5f4;
}
</style>

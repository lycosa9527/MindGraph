<script setup lang="ts">
/**
 * File-tab / mobile control: optimize the current diagram from its own content.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import { ElCheckbox } from 'element-plus'

import { Sparkles } from '@lucide/vue'

import MmToolbarLabel from '@/components/canvas/MmToolbarLabel.vue'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import {
  DEFAULT_OPTIMIZE_CONSTRAINTS,
  type DiagramOptimizeConstraints,
  type DiagramOptimizePolicy,
  useCanvasDiagramOptimize,
} from '@/composables/canvasToolbar/useCanvasDiagramOptimize'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'

const props = withDefaults(
  defineProps<{
    compact?: boolean
    shortLabels?: boolean
    mobile?: boolean
  }>(),
  { compact: false, shortLabels: false, mobile: false }
)

const { t } = useLanguage()
const { showCanvasAiFeatures } = useLearningAiGate()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const { optimizing, optimizeCurrentDiagram } = useCanvasDiagramOptimize()

const dialogOpen = ref(false)
const policy = ref<DiagramOptimizePolicy>('structure')
const constraints = ref<DiagramOptimizeConstraints>({ ...DEFAULT_OPTIMIZE_CONSTRAINTS })
const progressFill = ref(0)

const contentReady = computed(
  () =>
    constraints.value.lockTheme ||
    constraints.value.lockFramework ||
    constraints.value.keepExistingNodes ||
    constraints.value.lockKnowledge
)

let progressTimer: number | null = null
let progressStartedAt = 0

function stopProgress(): void {
  if (progressTimer !== null) {
    window.clearInterval(progressTimer)
    progressTimer = null
  }
}

function easeOptimizeFill(elapsedMs: number): number {
  const seconds = elapsedMs / 1000
  return Math.min(90, Math.round(8 + 82 * (1 - Math.exp(-seconds / 12))))
}

function startProgress(): void {
  stopProgress()
  progressStartedAt = Date.now()
  progressFill.value = 8
  progressTimer = window.setInterval(() => {
    progressFill.value = easeOptimizeFill(Date.now() - progressStartedAt)
  }, 200)
}

watch(optimizing, (busy) => {
  if (busy) {
    startProgress()
    return
  }
  stopProgress()
  progressFill.value = 0
})

onUnmounted(stopProgress)

function openDialog(): void {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  policy.value = 'structure'
  constraints.value = { ...DEFAULT_OPTIMIZE_CONSTRAINTS }
  dialogOpen.value = true
}

function closeDialog(): void {
  if (optimizing.value) {
    return
  }
  dialogOpen.value = false
}

async function confirmOptimize(): Promise<void> {
  const ok = await optimizeCurrentDiagram(policy.value, constraints.value)
  if (ok) {
    dialogOpen.value = false
  }
}
</script>

<template>
  <template v-if="showCanvasAiFeatures">
    <I18nTooltip
      v-if="!props.mobile"
      :k="aiBlockedByCollab ? 'canvas.toolbar.collabAiBlocked' : 'canvas.optimize.button'"
      placement="bottom"
      :disabled="props.shortLabels || !props.compact"
    >
      <span class="inline-flex">
        <button
          type="button"
          class="mm-btn"
          :class="{ 'is-dimmed': aiBlockedByCollab }"
          :disabled="optimizing"
          :aria-label="t('canvas.optimize.button')"
          @click="openDialog"
        >
          <Sparkles class="w-4 h-4" />
          <MmToolbarLabel
            class="mm-btn__label"
            k="canvas.optimize.button"
          />
        </button>
      </span>
    </I18nTooltip>
    <button
      v-else
      type="button"
      class="bottom-btn flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-gray-100 active:bg-gray-200"
      :disabled="optimizing"
      :aria-label="t('canvas.optimize.button')"
      @click="openDialog"
    >
      <Sparkles
        :size="16"
        class="text-gray-700"
      />
      <span class="text-xs font-medium text-gray-700">
        <I18nText k="canvas.optimize.button" />
      </span>
    </button>

    <SwissGlassDialog
      v-model="dialogOpen"
      :ribbon="t('canvas.ribbon.file')"
      ribbon-key="canvas.ribbon.file"
      :title="t('canvas.optimize.title')"
      title-key="canvas.optimize.title"
      :line1="t('canvas.optimize.lead')"
      line1-key="canvas.optimize.lead"
      :icon="Sparkles"
      width="min(480px, 92vw)"
      :close-on-click-modal="!optimizing"
      above-canvas-chrome
    >
      <div
        class="swiss-glass-stack"
        role="radiogroup"
        :aria-label="t('canvas.optimize.title')"
      >
        <button
          type="button"
          class="mm-optimize__policy"
          :class="{ 'is-active': policy === 'structure' }"
          role="radio"
          :aria-checked="policy === 'structure'"
          :disabled="optimizing"
          @click="policy = 'structure'"
        >
          <span class="mm-optimize__policy-title">
            <I18nText k="canvas.optimize.policy.structure" />
          </span>
          <span class="mm-optimize__policy-desc">
            <I18nText k="canvas.optimize.policy.structureDesc" />
          </span>
        </button>
        <button
          type="button"
          class="mm-optimize__policy"
          :class="{ 'is-active': policy === 'content' }"
          role="radio"
          :aria-checked="policy === 'content'"
          :disabled="optimizing"
          @click="policy = 'content'"
        >
          <span class="mm-optimize__policy-title">
            <I18nText k="canvas.optimize.policy.content" />
          </span>
          <span class="mm-optimize__policy-desc">
            <I18nText k="canvas.optimize.policy.contentDesc" />
          </span>
        </button>
        <div
          v-if="policy === 'content'"
          class="mm-optimize__constraints"
        >
          <p class="swiss-glass-field__kicker">
            <I18nText k="canvas.optimize.constraintsTitle" />
          </p>
          <ElCheckbox
            v-model="constraints.lockTheme"
            class="mm-optimize__constraint"
            :disabled="optimizing"
          >
            <I18nText k="canvas.optimize.constraint.theme" />
          </ElCheckbox>
          <ElCheckbox
            v-model="constraints.lockFramework"
            class="mm-optimize__constraint"
            :disabled="optimizing"
          >
            <I18nText k="canvas.optimize.constraint.framework" />
          </ElCheckbox>
          <ElCheckbox
            v-model="constraints.keepExistingNodes"
            class="mm-optimize__constraint"
            :disabled="optimizing"
          >
            <I18nText k="canvas.optimize.constraint.existingNodes" />
          </ElCheckbox>
          <ElCheckbox
            v-model="constraints.lockKnowledge"
            class="mm-optimize__constraint"
            :disabled="optimizing"
          >
            <I18nText k="canvas.optimize.constraint.knowledge" />
          </ElCheckbox>
        </div>
      </div>
      <template #footer>
        <div class="swiss-glass-footer">
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            :disabled="optimizing"
            @click="closeDialog"
          >
            <I18nText k="common.cancel" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22 mm-optimize__confirm"
            :class="{ 'is-busy': optimizing }"
            :style="optimizing ? { '--mm-optimize-fill': `${progressFill}%` } : undefined"
            :disabled="optimizing || (policy === 'content' && !contentReady)"
            :role="optimizing ? 'progressbar' : undefined"
            :aria-valuemin="optimizing ? 0 : undefined"
            :aria-valuemax="optimizing ? 100 : undefined"
            :aria-valuenow="optimizing ? progressFill : undefined"
            :aria-live="optimizing ? 'polite' : undefined"
            @click="confirmOptimize"
          >
            <span class="mm-optimize__confirm-label">
              <I18nText :k="optimizing ? 'canvas.optimize.running' : 'canvas.optimize.confirm'" />
            </span>
          </button>
        </div>
      </template>
    </SwissGlassDialog>
  </template>
</template>

<style scoped>
.mm-optimize__policy {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.2rem;
  width: 100%;
  padding: 0.7rem 0.85rem;
  border: 1px solid rgb(231 229 228);
  border-radius: 10px;
  background: rgb(255 255 255 / 0.78);
  font-family: inherit;
  text-align: start;
  cursor: pointer;
}

.mm-optimize__policy.is-active {
  border-color: #c7d2fe;
  box-shadow: 0 0 0 3px rgb(99 102 241 / 0.12);
}

.mm-optimize__policy-title {
  font-size: 13px;
  font-weight: 700;
  line-height: 1.35;
  color: var(--ai-ink, #1f2937);
}

.mm-optimize__policy-desc {
  font-size: 12px;
  font-weight: 500;
  line-height: 1.5;
  color: var(--ai-muted, #6b7280);
}

.mm-optimize__constraints {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  padding-top: 0.15rem;
}

.mm-optimize__constraint {
  margin-right: 0;
  height: auto;
  align-items: flex-start;
  white-space: normal;
}

.mm-optimize__constraint :deep(.el-checkbox__input) {
  margin-top: 0.15rem;
}

.mm-optimize__constraint :deep(.el-checkbox__inner) {
  border-color: #d6d3d1;
}

.mm-optimize__constraint :deep(.el-checkbox__inner:hover),
.mm-optimize__constraint :deep(.el-checkbox__input.is-focus .el-checkbox__inner) {
  border-color: #6366f1;
}

.mm-optimize__constraint :deep(.el-checkbox__input.is-checked .el-checkbox__inner) {
  background-color: #6366f1;
  border-color: #6366f1;
}

.mm-optimize__constraint :deep(.el-checkbox__label) {
  font-family: inherit;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
  color: var(--ai-ink, #1f2937);
  white-space: normal;
}

@property --mm-optimize-ring-angle {
  syntax: '<angle>';
  inherits: false;
  initial-value: 0deg;
}

.mm-optimize__confirm {
  position: relative;
  overflow: hidden;
  font-family: inherit;
}

.mm-optimize__confirm-label {
  position: relative;
  z-index: 1;
}

.mm-optimize__confirm.mind-map-side-rail-btn--primary.is-busy,
.mm-optimize__confirm.mind-map-side-rail-btn--primary.is-busy:disabled {
  --mm-optimize-fill: 0%;
  overflow: hidden;
  border-color: transparent;
  background: #1e3a8a;
  color: #fff;
  box-shadow: none;
  opacity: 1;
  cursor: wait;
}

.mm-optimize__confirm.is-busy::after {
  content: '';
  position: absolute;
  top: 2px;
  bottom: 2px;
  left: 2px;
  width: var(--mm-optimize-fill);
  max-width: calc(100% - 4px);
  border-radius: 8px;
  pointer-events: none;
  z-index: 0;
  background: linear-gradient(90deg, #1d4ed8 0%, #2563eb 40%, #3b82f6 72%, #93c5fd 100%);
  transition: width 0.45s ease;
}

.mm-optimize__confirm.is-busy .mm-optimize__confirm-label {
  text-shadow: 0 1px 2px rgb(15 23 42 / 0.35);
}

.mm-optimize__confirm.is-busy::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 10px;
  padding: 2px;
  --mm-optimize-ring-angle: 0deg;
  pointer-events: none;
  z-index: 0;
  background: conic-gradient(
    from var(--mm-optimize-ring-angle) at 50% 50%,
    rgb(191 219 254 / 0.2) 0deg,
    rgb(219 234 254 / 0.12) 50deg,
    #93c5fd 130deg,
    #dbeafe 180deg,
    #60a5fa 230deg,
    rgb(219 234 254 / 0.12) 310deg,
    rgb(191 219 254 / 0.2) 360deg
  );
  mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  -webkit-mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  mask-composite: exclude;
  -webkit-mask-composite: xor;
  animation: mm-optimize-ring-spin 2.5s linear infinite;
}

@keyframes mm-optimize-ring-spin {
  to {
    --mm-optimize-ring-angle: 360deg;
  }
}

.mm-optimize__policy:disabled {
  cursor: wait;
}
</style>

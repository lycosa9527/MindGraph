<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { PanelLeftOpen } from '@lucide/vue'

import TrainingAnimPane from '@/components/training/TrainingAnimPane.vue'
import TrainingBuilderFilmstrip from '@/components/training/TrainingBuilderFilmstrip.vue'
import TrainingBuilderInfoDialog from '@/components/training/TrainingBuilderInfoDialog.vue'
import TrainingBuilderNotes from '@/components/training/TrainingBuilderNotes.vue'
import TrainingBuilderStage from '@/components/training/TrainingBuilderStage.vue'
import TrainingBuilderToolbar from '@/components/training/TrainingBuilderToolbar.vue'
import TrainingCourseExportDialog from '@/components/training/TrainingCourseExportDialog.vue'
import TrainingFindReplaceDialog from '@/components/training/TrainingFindReplaceDialog.vue'
import TrainingTeacherPreview from '@/components/training/TrainingTeacherPreview.vue'
import { useLanguage } from '@/composables'
import {
  builderDiagramSession,
  focusBuilderDiagramNode,
  isBoundToStep,
} from '@/composables/training/builderDiagramBridge'
import { readFocusNodeId } from '@/composables/training/trainingInteract'
import { glassesHoldVoice } from '@/composables/training/useGlassesSlidePlay'
import { useTrainingAnimEditor } from '@/composables/training/useTrainingAnimEditor'
import { useTrainingBuilderSession } from '@/composables/training/useTrainingBuilderSession'
import { useTrainingSlideCommands } from '@/composables/training/useTrainingSlideCommands'
import { type InsertShapeForm, tableSize } from '@/config/trainingInsert'
import { TRAINING_TEXT_STROKE_NONE } from '@/config/trainingTextBubbles'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingInsertField, TrainingSlideTransition } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const { t } = useLanguage()
const builder = useTrainingBuilderStore()
const railCollapsed = ref(false)
const transitionPreview = ref(0)
const {
  animPreview,
  animPane,
  selectedMarkId,
  animNodes,
  onAnim,
  onAnimOrder,
  onAnimPlace,
  onReveal,
  onAnimPreview,
} = useTrainingAnimEditor()
const {
  steps,
  selected,
  busy,
  infoOpen,
  previewing,
  previewFree,
  thumbs,
  current,
  stageThumb,
  hibernated,
  previewCanPrev,
  previewCanNext,
} = storeToRefs(builder)

const title = computed({
  get: () => builder.title,
  set: (value: string) => builder.setTitle(value),
})
const description = computed({
  get: () => builder.description,
  set: (value: string) => builder.setDescription(value),
})
const menuLabel = computed({
  get: () => builder.menuLabel,
  set: (value: string) => builder.setMenuLabel(value),
})

const session = useTrainingBuilderSession()
const {
  selectStep,
  addSlide,
  removeStep,
  duplicateStep,
  moveStep,
  onUpload,
  addImageSlides,
  save,
  onAddText,
  onInsertPicture,
  previewMove,
  onTopicsDrop,
  onLockArm,
  onLock,
  saveLabel,
  saveTone,
} = session
const { canPaste: canPasteSlides, runSlideCommand } = useTrainingSlideCommands(session)

function onTransition(value: TrainingSlideTransition | null): void {
  const step = builder.current
  if (!step) return
  assignTrainingStepField(step, 'transition', value)
  builder.wake()
}

function onTransitionAll(): void {
  const value = builder.current?.transition ?? null
  for (const step of builder.steps) {
    assignTrainingStepField(step, 'transition', value ? { ...value } : null)
  }
  builder.wake()
}

function onHideSlide(index: number): void {
  const step = builder.steps[index]
  if (step) assignTrainingStepField(step, 'hidden', !step.hidden)
}

/** Home / End skip hidden slides; a typed number may open a hidden one, as in PowerPoint. */
function onPreviewJump(target: number | 'first' | 'last'): void {
  const shown = builder.steps.flatMap((step, index) => (step.hidden ? [] : [index]))
  let index = target
  if (target === 'first') index = shown[0] ?? -1
  else if (target === 'last') index = shown[shown.length - 1] ?? -1
  if (typeof index !== 'number' || index < 0 || index >= builder.steps.length) return
  void selectStep(index)
}

function onTransitionPreview(): void {
  transitionPreview.value += 1
}

function fitPlayCanvas(): void {
  const step = builder.current
  const nodeId = step ? readFocusNodeId(step) : null
  if (nodeId) {
    focusBuilderDiagramNode(nodeId, step)
    return
  }
  if (!isBoundToStep(step)) return
  builderDiagramSession.value?.viewBus.emit('view:fit_to_canvas_requested', {
    animate: true,
    userInitiated: true,
  })
}

watch(previewing, (on) => {
  if (!on) {
    glassesHoldVoice.value = false
    return
  }
  fitPlayCanvas()
})

function onInsertShape(form: InsertShapeForm): void {
  builder.addCurrentOverlay('shape', { form })
}

function onInsertTable(size: { rows: number; cols: number }): void {
  builder.addCurrentOverlay('table', tableSize(size.rows, size.cols))
}

function onInsertField(field: TrainingInsertField): void {
  builder.addCurrentOverlay('text', {
    field,
    form: 'box',
    text: '',
    stroke: TRAINING_TEXT_STROKE_NONE,
  })
}

function onInsertComment(): void {
  builder.addCurrentOverlay('text', { form: 'box', text: '', stroke: '#f59e0b' })
}

function onVodResize(size: { width: number; height: number }): void {
  const step = builder.current
  if (!step) return
  step.vod_width = size.width
  step.vod_height = size.height
}
</script>

<template>
  <div
    class="training-page"
    :class="{ 'training-page--play': previewing }"
  >
    <TrainingBuilderToolbar
      v-if="current"
      v-show="!previewing"
      :step="current"
      :previewing="previewing"
      :save-label="saveLabel"
      :save-tone="saveTone"
      :anim-pane="animPane"
      @awake="builder.wake()"
      @page="builder.applyCurrentPage($event)"
      @text="onAddText"
      @emoji="builder.addCurrentOverlay('emoji', { glyph: $event })"
      @insert-shape="onInsertShape"
      @insert-table="onInsertTable"
      @insert-field="onInsertField"
      @insert-comment="onInsertComment"
      @arrow="builder.addCurrentOverlay('arrow', $event)"
      @spotlight="builder.addCurrentOverlay('spotlight')"
      @role="builder.addCurrentOverlay('role', { role: $event })"
      @role-asset="
        builder.addCurrentOverlay('role', {
          asset_id: $event.id,
          src: $event.url,
          x: 88,
          y: 64,
        })
      "
      @image="onInsertPicture"
      @lock-arm="onLockArm"
      @lock="onLock(selected)"
      @save="save"
      @info="builder.setInfoOpen(true)"
      @preview="builder.togglePreview()"
      @transition="onTransition"
      @transition-preview="onTransitionPreview"
      @transition-all="onTransitionAll"
      @anim-pane="animPane = $event"
    />
    <TrainingBuilderInfoDialog
      v-model:open="infoOpen"
      v-model:title="title"
      v-model:description="description"
      v-model:menu-label="menuLabel"
      :busy="busy"
      @cover="onUpload('cover', $event)"
      @save="save"
    />
    <TrainingFindReplaceDialog @go="selectStep" />
    <TrainingCourseExportDialog :select="selectStep" />
    <div class="editor">
      <TrainingBuilderFilmstrip
        v-show="!previewing"
        :collapsed="railCollapsed"
        :steps="steps"
        :selected="selected"
        :thumbs="thumbs"
        :busy="busy"
        :can-paste="canPasteSlides"
        @select="selectStep"
        @add="addSlide"
        @images="addImageSlides"
        @remove="removeStep"
        @duplicate="duplicateStep"
        @hide="onHideSlide"
        @slides="runSlideCommand"
        @move="moveStep"
        @lock-arm="onLockArm"
        @lock="onLock"
        @update:collapsed="railCollapsed = $event"
      />
      <section
        v-if="current"
        class="editor__main"
      >
        <TrainingBuilderStage
          :step="current"
          :index="selected"
          :thumb="stageThumb"
          :hibernated="hibernated"
          :playing="previewing"
          :play-audio="
            !glassesHoldVoice &&
            (!previewing || current.page_key === 'canvas' || current.type === 'canvas')
          "
          :can-next="previewCanNext"
          :transition-preview="transitionPreview"
          :anim-preview="animPreview"
          :selected-mark="selectedMarkId"
          @select-mark="selectedMarkId = $event"
          @wake="builder.wake()"
          @topics="onTopicsDrop"
          @resize="onVodResize"
          @next="previewMove(1)"
        />
        <TrainingBuilderNotes
          v-show="!previewing"
          :step="current"
        >
          <template
            v-if="railCollapsed"
            #lead
          >
            <button
              type="button"
              class="editor__rail"
              :title="t('training.builder.expandSlides')"
              :aria-label="t('training.builder.expandSlides')"
              aria-expanded="false"
              @click="railCollapsed = false"
            >
              <PanelLeftOpen
                :size="18"
                aria-hidden="true"
              />
            </button>
          </template>
        </TrainingBuilderNotes>
      </section>
      <TrainingAnimPane
        v-if="current && animPane && !previewing"
        :step="current"
        :selected-id="selectedMarkId"
        :nodes="animNodes"
        @close="animPane = false"
        @select="selectedMarkId = $event"
        @assign="onAnim"
        @reorder="onAnimOrder"
        @place="onAnimPlace"
        @reveal="onReveal"
        @preview="onAnimPreview"
      />
      <TrainingTeacherPreview
        v-if="previewing && current"
        :step="current"
        :can-prev="previewCanPrev"
        :can-next="previewCanNext"
        :free="previewFree"
        @close="builder.setPreviewing(false)"
        @prev="previewMove(-1)"
        @next="previewMove(1)"
        @jump="onPreviewJump"
        @resize="onVodResize"
        @mode="builder.setPreviewFree($event === 'free')"
      />
    </div>
  </div>
</template>

<style scoped>
.training-page {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
  background: #fafaf9;
}
.training-page--play {
  position: fixed;
  inset: 0;
  z-index: 70;
  background: #f8fafc;
}
.training-page--play .editor__main {
  gap: 0;
  padding: 0;
}
.editor {
  position: relative;
  display: flex;
  flex: 1;
  min-height: 0;
}
.editor__rail {
  display: flex;
  width: 2rem;
  height: 2rem;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #57534e;
  cursor: pointer;
}
.editor__rail:hover {
  background: #f5f5f4;
  color: #1c1917;
}
.editor__main {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 0.75rem;
  padding: 0.85rem 1rem 1rem;
}
@media (max-width: 768px) {
  .editor {
    flex-direction: column;
  }
}
</style>

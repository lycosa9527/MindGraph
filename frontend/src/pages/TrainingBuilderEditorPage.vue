<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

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
import TrainingInteractPane from '@/components/training/TrainingInteractPane.vue'
import TrainingPropsPane from '@/components/training/TrainingPropsPane.vue'
import TrainingSideColumn, {
  type TrainingSideTab,
} from '@/components/training/TrainingSideColumn.vue'
import TrainingTeacherPreview from '@/components/training/TrainingTeacherPreview.vue'
import { useLanguage } from '@/composables'
import { eventBus } from '@/composables/core/useEventBus'
import {
  closeDragPracticeSetup,
  dragPracticeSetupOpen,
  exitDragPractice,
  isDragPracticeSplitOpen,
} from '@/composables/mindMap/useDragPractice'
import { builderDiagramSession, isBoundToStep } from '@/composables/training/builderDiagramBridge'
import { DIAGRAM_FRAME_ID } from '@/composables/training/diagramBoxPick'
import { listenForInteractTries } from '@/composables/training/trainingInteractRehearsal'
import { playJumpIndex } from '@/composables/training/trainingPlayCursor'
import { glassesHoldVoice } from '@/composables/training/useGlassesSlidePlay'
import { useTrainingAnimEditor } from '@/composables/training/useTrainingAnimEditor'
import { useTrainingBuilderSession } from '@/composables/training/useTrainingBuilderSession'
import { useTrainingBuilderShortcuts } from '@/composables/training/useTrainingBuilderShortcuts'
import { useTrainingSlideCommands } from '@/composables/training/useTrainingSlideCommands'
import { type InsertShapeForm, tableSize } from '@/config/trainingInsert'
import { TRAINING_TEXT_STROKE_NONE } from '@/config/trainingTextBubbles'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingInsertField, TrainingSlideTransition } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const { t } = useLanguage()
listenForInteractTries()
const router = useRouter()
const builder = useTrainingBuilderStore()
const railCollapsed = ref(false)
const sideOpen = ref(false)
const sideTab = ref<TrainingSideTab>('props')
const transitionPreview = ref(0)
const {
  animPreview,
  animPane,
  animPanePreserve,
  selectedMarkId,
  animNodes,
  onAnim,
  onAnimOrder,
  onAnimPlace,
  onAnimAdvance,
  onReveal,
  onAnimPreview,
} = useTrainingAnimEditor()

watch(animPane, (open) => {
  if (!open) return
  sideOpen.value = true
  sideTab.value = 'anim'
})

function syncAnimMode(): void {
  const wantAnim = sideOpen.value && sideTab.value === 'anim'
  if (wantAnim === animPane.value) return
  if (wantAnim) animPanePreserve.value = Boolean(selectedMarkId.value)
  animPane.value = wantAnim
}

function onSideTab(tab: TrainingSideTab): void {
  sideTab.value = tab
  syncAnimMode()
}

function closeSide(): void {
  sideOpen.value = false
  animPane.value = false
  if (dragPracticeSetupOpen.value) closeDragPracticeSetup()
  if (isDragPracticeSplitOpen()) exitDragPractice()
}

function onAnimPane(open: boolean): void {
  if (!open) {
    closeSide()
    return
  }
  sideOpen.value = true
  sideTab.value = 'anim'
  if (!animPane.value) animPane.value = true
}

function openDiagramProperties(): void {
  selectedMarkId.value = DIAGRAM_FRAME_ID
  sideOpen.value = true
  sideTab.value = 'props'
  syncAnimMode()
}

function onDiagramFrameCommand(payload: {
  command: 'format' | 'fit' | 'delete' | 'interact'
}): void {
  if (payload.command === 'format') {
    openDiagramProperties()
    return
  }
  if (payload.command === 'delete' && selectedMarkId.value === DIAGRAM_FRAME_ID) {
    selectedMarkId.value = null
  }
}

const stopDiagramFrame = eventBus.on('training:diagram_frame_command', onDiagramFrameCommand)
onUnmounted(stopDiagramFrame)

function onSelectMark(id: string | null): void {
  selectedMarkId.value = id
  if (!id) return
  const wasOpen = sideOpen.value
  sideOpen.value = true
  const overlay = builder.current?.overlays?.find((row) => row.id === id)
  const styled =
    overlay?.kind === 'text' ||
    overlay?.kind === 'shape' ||
    overlay?.kind === 'table' ||
    overlay?.kind === 'image'
  if (styled || !wasOpen) sideTab.value = 'props'
  syncAnimMode()
}

const {
  steps,
  selected,
  busy,
  infoOpen,
  courseId,
  previewing,
  previewFree,
  thumbs,
  current,
  stageThumb,
  hibernated,
  previewCanPrev,
  previewCanNext,
} = storeToRefs(builder)

watch(
  () => !previewing.value && (dragPracticeSetupOpen.value || isDragPracticeSplitOpen()),
  (open) => {
    if (!open) return
    sideOpen.value = true
    sideTab.value = 'interact'
    syncAnimMode()
  }
)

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
  moveStep,
  onUpload,
  addImageSlides,
  save,
  onAddText,
  onInsertPicture,
  previewMove,
  onTopicsDrop,
  saveLabel,
  saveTone,
  publishState,
  publish,
} = session
const { canPaste: canPasteSlides, runSlideCommand } = useTrainingSlideCommands(session)
useTrainingBuilderShortcuts({ save, selectStep })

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

/** Home / End skip hidden slides; a typed number may open a hidden one, as in PowerPoint. */
function onPreviewJump(target: number | 'first' | 'last'): void {
  const index = playJumpIndex(builder.steps, target)
  if (index >= 0) void selectStep(index)
}

function onTransitionPreview(): void {
  transitionPreview.value += 1
}

function fitPlayCanvas(): void {
  const step = builder.current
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

function onDeleted(): void {
  builder.setInfoOpen(false)
  void router.push({ name: 'TrainingBuilder' })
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
      :selected-id="selectedMarkId"
      :save-label="saveLabel"
      :save-tone="saveTone"
      :publish-state="publishState"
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
      @save="save"
      @publish="publish"
      @info="builder.setInfoOpen(true)"
      @preview="builder.togglePreview()"
      @transition="onTransition"
      @transition-preview="onTransitionPreview"
      @transition-all="onTransitionAll"
      @anim-pane="onAnimPane"
    />
    <TrainingBuilderInfoDialog
      v-model:open="infoOpen"
      v-model:title="title"
      v-model:description="description"
      v-model:menu-label="menuLabel"
      :busy="busy"
      :system="builder.isSystem"
      :course-id="courseId"
      @cover="onUpload('cover', $event)"
      @save="save"
      @deleted="onDeleted"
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
        @slides="runSlideCommand"
        @move="moveStep"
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
          :play-audio="!previewing && !glassesHoldVoice"
          :can-next="previewCanNext"
          :transition-preview="transitionPreview"
          :anim-preview="animPreview"
          :selected-mark="selectedMarkId"
          @select-mark="onSelectMark"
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
      <TrainingSideColumn
        v-if="current && sideOpen && !previewing"
        :tab="sideTab"
        @tab="onSideTab"
        @close="closeSide"
      >
        <TrainingPropsPane
          v-show="sideTab === 'props'"
          :step="current"
          :selected-id="selectedMarkId"
          @awake="builder.wake()"
        />
        <TrainingAnimPane
          v-show="sideTab === 'anim'"
          embedded
          :step="current"
          :selected-id="selectedMarkId"
          :nodes="animNodes"
          @close="closeSide"
          @select="selectedMarkId = $event"
          @assign="onAnim"
          @reorder="onAnimOrder"
          @place="onAnimPlace"
          @reveal="onReveal"
          @preview="onAnimPreview"
          @advance="onAnimAdvance"
        />
        <TrainingInteractPane
          v-show="sideTab === 'interact'"
          mode="author"
          :step="current"
        />
      </TrainingSideColumn>
      <TrainingTeacherPreview
        v-if="previewing && current"
        :step="current"
        :can-prev="previewCanPrev"
        :can-next="previewCanNext"
        :free="previewFree"
        stage-behind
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

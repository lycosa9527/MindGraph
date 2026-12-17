<script setup lang="ts">
/**
 * Export the course as a PDF handout or a PowerPoint deck (one picture per slide).
 */
import { computed, ref } from 'vue'

import { FileDown, FileText, Package, Presentation } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage, useNotifications } from '@/composables'
import { builderExportOpen } from '@/composables/training/trainingBuilderPanels'
import {
  type CourseExportFormat,
  useTrainingCourseExport,
} from '@/composables/training/useTrainingCourseExport'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'

const props = defineProps<{
  select: (index: number) => Promise<void>
}>()

const { t } = useLanguage()
const notify = useNotifications()
const builder = useTrainingBuilderStore()
const { progress, exportCourse } = useTrainingCourseExport((index) => props.select(index))
const format = ref<CourseExportFormat>('pdf')
const includeHidden = ref(false)
const includeNotes = ref(true)

const FORMATS = [
  { id: 'pdf', icon: FileText, labelKey: 'training.builder.exportPdf' },
  { id: 'pptx', icon: Presentation, labelKey: 'training.builder.exportPptx' },
  { id: 'scorm', icon: Package, labelKey: 'training.builder.exportScorm' },
] as const

const hiddenCount = computed(() => builder.steps.filter((step) => step.hidden).length)
const slideCount = computed(() =>
  includeHidden.value ? builder.steps.length : builder.steps.length - hiddenCount.value
)
const progressLabel = computed(() =>
  progress.value
    ? t('training.builder.exportProgress', {
        done: progress.value.done,
        total: progress.value.total,
      })
    : ''
)

const open = computed({
  get: () => builderExportOpen.value,
  set: (value: boolean) => {
    if (!progress.value) builderExportOpen.value = value
  },
})

async function run(): Promise<void> {
  try {
    const done = await exportCourse({
      format: format.value,
      includeHidden: includeHidden.value,
      includeNotes: includeNotes.value,
    })
    if (!done) return
    builderExportOpen.value = false
    notify.successKey('training.builder.exportDone')
  } catch (error) {
    const unpublished = error instanceof Error && error.message === 'unpublished'
    notify.errorKey(
      unpublished ? 'training.builder.scormNeedsPublish' : 'training.builder.exportFailed'
    )
  }
}
</script>

<template>
  <SwissGlassDialog
    v-model="open"
    :ribbon="t('training.builder')"
    ribbon-key="training.builder"
    :title="t('training.builder.exportTitle')"
    title-key="training.builder.exportTitle"
    :line1="t('training.builder.exportHint')"
    line1-key="training.builder.exportHint"
    :icon="FileDown"
    width="min(440px, 92vw)"
    above-canvas-chrome
  >
    <div class="export">
      <div
        class="export__formats"
        role="radiogroup"
        :aria-label="t('training.builder.exportTitle')"
      >
        <button
          v-for="row in FORMATS"
          :key="row.id"
          type="button"
          role="radio"
          class="export__format"
          :class="{ 'is-active': format === row.id }"
          :aria-checked="format === row.id"
          :disabled="Boolean(progress)"
          @click="format = row.id"
        >
          <component
            :is="row.icon"
            :size="20"
            aria-hidden="true"
          />
          <I18nText :k="row.labelKey" />
        </button>
      </div>
      <label
        v-if="hiddenCount && format !== 'scorm'"
        class="export__check"
      >
        <input
          v-model="includeHidden"
          type="checkbox"
          :disabled="Boolean(progress)"
        />
        <I18nText k="training.builder.exportIncludeHidden" />
      </label>
      <label
        v-if="format === 'pptx'"
        class="export__check"
      >
        <input
          v-model="includeNotes"
          type="checkbox"
          :disabled="Boolean(progress)"
        />
        <I18nText k="training.builder.exportIncludeNotes" />
      </label>
      <p
        v-if="format === 'pptx'"
        class="export__note"
      >
        <I18nText k="training.builder.exportPptxNote" />
      </p>
      <p
        v-if="format === 'scorm'"
        class="export__note"
      >
        <I18nText k="training.builder.exportScormNote" />
      </p>
      <p
        v-if="format === 'scorm'"
        class="export__note"
      >
        <I18nText k="training.builder.exportScormPublishedNote" />
      </p>
      <div
        v-if="progress"
        class="export__progress"
      >
        <div class="export__bar">
          <span :style="{ width: `${(progress.done / Math.max(1, progress.total)) * 100}%` }" />
        </div>
        <span>{{ progressLabel }}</span>
      </div>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="Boolean(progress) || (format === 'scorm' ? !builder.courseId : slideCount < 1)"
          @click="run"
        >
          <FileDown
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="training.builder.exportRun" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.export {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
}
.export__formats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 0.5rem;
}
.export__format {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.35rem;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
  padding: 0.8rem 0.5rem;
  font-size: 12.5px;
  color: #44403c;
  cursor: pointer;
}
.export__format:hover:not(:disabled) {
  background: #f5f5f4;
}
.export__format.is-active {
  border-color: #1c1917;
  background: #f5f5f4;
  color: #1c1917;
}
.export__check {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 12.5px;
  color: #44403c;
  cursor: pointer;
}
.export__check input {
  accent-color: #44403c;
}
.export__note {
  margin: 0;
  font-size: 12px;
  color: #78716c;
}
.export__progress {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  font-size: 12px;
  color: #57534e;
}
.export__bar {
  flex: 1;
  height: 6px;
  overflow: hidden;
  border-radius: 999px;
  background: #e7e5e4;
}
.export__bar span {
  display: block;
  height: 100%;
  background: #44403c;
  transition: width 0.25s;
}
</style>

<script setup lang="ts">
/**
 * Right-hand preview of the standalone classroom HTML page.
 */
import { computed } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  classroomLessonGenerateError,
  classroomLessonGenerateState,
  classroomLessonPageHtml,
} from '@/composables/mindMap/classroomInteraction'

const { t } = useLanguage()
const html = classroomLessonPageHtml
const emptyKey = computed(() => {
  if (classroomLessonGenerateState.value === 'empty')
    return 'canvas.classroomInteraction.needBranches'
  if (classroomLessonGenerateState.value === 'needPlan')
    return 'canvas.classroomInteraction.needActivities'
  if (classroomLessonGenerateState.value === 'generating')
    return 'canvas.classroomInteraction.generating'
  if (classroomLessonGenerateState.value === 'failed')
    return 'canvas.classroomInteraction.generateFailed'
  return 'canvas.classroomInteraction.generateHint'
})

function downloadHtml(): void {
  if (!html.value) return
  const blob = new Blob([html.value], { type: 'text/html;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'classroom-interaction.html'
  link.click()
  URL.revokeObjectURL(url)
}

function openTab(): void {
  if (!html.value) return
  const blob = new Blob([html.value], { type: 'text/html;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  window.open(url, '_blank', 'noopener')
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
</script>

<template>
  <aside
    class="classroom-interaction-preview"
    :aria-label="t('canvas.classroomInteraction.preview')"
  >
    <div class="classroom-interaction-preview__bar">
      <h2>
        <I18nText k="canvas.classroomInteraction.preview" />
      </h2>
      <div class="classroom-interaction-preview__actions">
        <button
          type="button"
          :disabled="!html"
          @click="openTab"
        >
          <I18nText k="canvas.classroomInteraction.openTab" />
        </button>
        <button
          type="button"
          class="is-primary"
          :disabled="!html"
          @click="downloadHtml"
        >
          <I18nText k="canvas.classroomInteraction.download" />
        </button>
      </div>
    </div>
    <iframe
      v-if="html"
      class="classroom-interaction-preview__frame"
      sandbox="allow-scripts allow-modals"
      :srcdoc="html"
      :title="t('canvas.classroomInteraction.preview')"
    />
    <p
      v-else
      class="classroom-interaction-preview__empty"
    >
      <template v-if="classroomLessonGenerateState === 'failed' && classroomLessonGenerateError">
        {{ classroomLessonGenerateError }}
      </template>
      <I18nText
        v-else
        :k="emptyKey"
      />
    </p>
  </aside>
</template>

<style scoped>
.classroom-interaction-preview {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  border-left: 1px solid #e7e5e4;
  background: #f5f5f4;
}
.classroom-interaction-preview__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  background: #fff;
  border-bottom: 1px solid #e7e5e4;
}
.classroom-interaction-preview__bar h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 650;
}
.classroom-interaction-preview__actions {
  display: flex;
  gap: 8px;
}
.classroom-interaction-preview__actions button {
  border: 1px solid #d6d3d1;
  background: #fff;
  border-radius: 999px;
  padding: 4px 10px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.classroom-interaction-preview__actions button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.classroom-interaction-preview__actions button.is-primary {
  background: #0f766e;
  border-color: #0f766e;
  color: #fff;
}
.classroom-interaction-preview__frame {
  flex: 1;
  min-height: 0;
  width: 100%;
  border: 0;
  background: #fff;
}
.classroom-interaction-preview__empty {
  margin: 24px 16px;
  color: #57534e;
  font-size: 14px;
}
</style>

<script setup lang="ts">
/**
 * Second page of the classroom form: a preset sequence, or a custom order.
 */
import { computed, ref } from 'vue'

import { ArrowDown, ArrowUp, GripVertical, Plus, Puzzle, Sparkles } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  CLASSROOM_ACTIVITIES,
  CLASSROOM_PRESETS,
  type ClassroomActivityId,
  classroomLessonActivityOrder,
  classroomLessonNotes,
  classroomLessonPlanMode,
  classroomLessonPreset,
} from '@/composables/mindMap/classroomInteraction'

const { t } = useLanguage()

const dragFrom = ref<number | null>(null)
const selectedMeta = computed(() =>
  t('canvas.classroomInteraction.selectedMeta', {
    n: classroomLessonActivityOrder.value.length,
  })
)

function chosen(id: ClassroomActivityId): boolean {
  return classroomLessonActivityOrder.value.includes(id)
}

function sequenceText(ids: readonly ClassroomActivityId[]): string {
  return ids.map((id) => t(`canvas.classroomInteraction.activity.${id}`)).join(' → ')
}

function presetNameKey(id: string): string {
  if (id === 'read-then-quiz') return 'canvas.classroomInteraction.preset.readThenQuiz'
  if (id === 'sheet-first') return 'canvas.classroomInteraction.preset.sheetFirst'
  return 'canvas.classroomInteraction.preset.scaffoldLadder'
}

function addActivity(id: ClassroomActivityId): void {
  if (classroomLessonActivityOrder.value.includes(id)) return
  classroomLessonActivityOrder.value = [...classroomLessonActivityOrder.value, id]
}

function removeActivity(id: ClassroomActivityId): void {
  classroomLessonActivityOrder.value = classroomLessonActivityOrder.value.filter(
    (item) => item !== id
  )
}

function moveActivity(index: number, delta: number): void {
  const next = [...classroomLessonActivityOrder.value]
  const target = index + delta
  const current = next[index]
  if (!current || target < 0 || target >= next.length) return
  next.splice(index, 1)
  next.splice(target, 0, current)
  classroomLessonActivityOrder.value = next
}

function onDragStart(index: number): void {
  dragFrom.value = index
}

function onDrop(index: number): void {
  const from = dragFrom.value
  dragFrom.value = null
  if (from === null || from === index) return
  const next = [...classroomLessonActivityOrder.value]
  const [item] = next.splice(from, 1)
  if (!item) return
  next.splice(index, 0, item)
  classroomLessonActivityOrder.value = next
}
</script>

<template>
  <div class="classroom-interaction-plan">
    <div
      class="classroom-interaction-plan__modes"
      role="tablist"
    >
      <button
        type="button"
        role="tab"
        :aria-selected="classroomLessonPlanMode === 'preset'"
        :class="{ 'is-on': classroomLessonPlanMode === 'preset' }"
        @click="classroomLessonPlanMode = 'preset'"
      >
        <Sparkles class="h-4 w-4" />
        <I18nText k="canvas.classroomInteraction.planPreset" />
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="classroomLessonPlanMode === 'custom'"
        :class="{ 'is-on': classroomLessonPlanMode === 'custom' }"
        @click="classroomLessonPlanMode = 'custom'"
      >
        <Puzzle class="h-4 w-4" />
        <I18nText k="canvas.classroomInteraction.planCustom" />
      </button>
    </div>
    <p class="classroom-interaction-plan__lead">
      <I18nText
        :k="
          classroomLessonPlanMode === 'preset'
            ? 'canvas.classroomInteraction.planPresetHint'
            : 'canvas.classroomInteraction.planCustomHint'
        "
      />
    </p>

    <div
      v-if="classroomLessonPlanMode === 'preset'"
      class="classroom-interaction-plan__presets"
      role="radiogroup"
      :aria-label="t('canvas.classroomInteraction.planPreset')"
    >
      <button
        v-for="preset in CLASSROOM_PRESETS"
        :key="preset.id"
        type="button"
        role="radio"
        :aria-checked="classroomLessonPreset === preset.id"
        :class="{ 'is-on': classroomLessonPreset === preset.id }"
        @click="classroomLessonPreset = preset.id"
      >
        <span class="classroom-interaction-plan__radio" />
        <span>
          <strong>
            <I18nText :k="presetNameKey(preset.id)" />
          </strong>
          <span class="classroom-interaction-plan__seq">{{ sequenceText(preset.activities) }}</span>
          <span class="classroom-interaction-plan__hint">
            <I18nText :k="`${presetNameKey(preset.id)}Hint`" />
          </span>
        </span>
      </button>
    </div>

    <div v-else>
      <div class="classroom-interaction-plan__library-head">
        <h3>
          <I18nText k="canvas.classroomInteraction.activityLibrary" />
        </h3>
        <span>
          <I18nText k="canvas.classroomInteraction.libraryHint" />
        </span>
      </div>
      <div class="classroom-interaction-plan__library">
        <button
          v-for="activity in CLASSROOM_ACTIVITIES"
          :key="activity"
          type="button"
          :disabled="chosen(activity)"
          :class="{ 'is-add': !chosen(activity) }"
          @click="addActivity(activity)"
        >
          <Plus
            v-if="!chosen(activity)"
            class="h-3.5 w-3.5"
          />
          <I18nText :k="`canvas.classroomInteraction.activity.${activity}`" />
        </button>
      </div>
      <div class="classroom-interaction-plan__library-head">
        <h3>
          <I18nText k="canvas.classroomInteraction.selectedActivities" />
        </h3>
        <span>{{ selectedMeta }}</span>
      </div>
      <ol class="classroom-interaction-plan__order">
        <li
          v-for="(activity, index) in classroomLessonActivityOrder"
          :key="activity"
          draggable="true"
          @dragstart="onDragStart(index)"
          @dragover.prevent
          @drop="onDrop(index)"
        >
          <GripVertical class="classroom-interaction-plan__grip h-4 w-4" />
          <span class="classroom-interaction-plan__index">{{ index + 1 }}</span>
          <span class="classroom-interaction-plan__copy">
            <strong>
              <I18nText :k="`canvas.classroomInteraction.activity.${activity}`" />
            </strong>
            <span class="classroom-interaction-plan__hint">
              <I18nText :k="`canvas.classroomInteraction.activity.${activity}Hint`" />
            </span>
          </span>
          <span class="classroom-interaction-plan__tools">
            <button
              type="button"
              :disabled="index === 0"
              :aria-label="t('canvas.classroomInteraction.moveUp')"
              @click="moveActivity(index, -1)"
            >
              <ArrowUp class="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              :disabled="index === classroomLessonActivityOrder.length - 1"
              :aria-label="t('canvas.classroomInteraction.moveDown')"
              @click="moveActivity(index, 1)"
            >
              <ArrowDown class="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              @click="removeActivity(activity)"
            >
              <I18nText k="canvas.classroomInteraction.removeActivity" />
            </button>
          </span>
        </li>
      </ol>
      <p class="classroom-interaction-plan__note">
        <I18nText k="canvas.classroomInteraction.orderHint" />
      </p>
    </div>

    <label class="classroom-interaction-plan__notes">
      <span>
        <I18nText k="canvas.classroomInteraction.feedbackKind" />
      </span>
      <textarea
        v-model="classroomLessonNotes"
        rows="3"
        :placeholder="t('canvas.classroomInteraction.extraNeedsPlaceholder')"
      />
    </label>
  </div>
</template>

<style scoped>
.classroom-interaction-plan__modes {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  padding: 4px;
  border-radius: 14px;
  background: #f3f4f6;
}
.classroom-interaction-plan__modes button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  border: 0;
  border-radius: 11px;
  background: transparent;
  color: #6b7280;
  font: inherit;
  font-size: 14px;
  font-weight: 650;
  padding: 10px 8px;
  cursor: pointer;
}
.classroom-interaction-plan__modes button.is-on {
  background: #fff;
  color: #2563eb;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06);
}
.classroom-interaction-plan__lead,
.classroom-interaction-plan__note {
  margin: 10px 0 14px;
  color: #9ca3af;
  font-size: 13px;
}
.classroom-interaction-plan__presets {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.classroom-interaction-plan__presets > button {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  width: 100%;
  border: 1px solid #e5e7eb;
  border-radius: 16px;
  background: #fff;
  color: #111827;
  font: inherit;
  text-align: left;
  padding: 14px 16px;
  cursor: pointer;
}
.classroom-interaction-plan__presets > button.is-on {
  border-color: #3b82f6;
  background: #f5f9ff;
}
.classroom-interaction-plan__radio {
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  margin-top: 2px;
  border: 1.5px solid #d1d5db;
  border-radius: 999px;
  background: #fff;
}
.classroom-interaction-plan__presets > button.is-on .classroom-interaction-plan__radio {
  border: 5px solid #2563eb;
}
.classroom-interaction-plan__presets strong,
.classroom-interaction-plan__order strong {
  display: block;
  font-size: 15px;
}
.classroom-interaction-plan__seq,
.classroom-interaction-plan__hint {
  display: block;
  margin-top: 2px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.45;
}
.classroom-interaction-plan__seq {
  color: #111827;
}
.classroom-interaction-plan__library-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin: 16px 0 10px;
}
.classroom-interaction-plan__library-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
}
.classroom-interaction-plan__library-head span {
  color: #9ca3af;
  font-size: 12px;
}
.classroom-interaction-plan__library {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.classroom-interaction-plan__library button,
.classroom-interaction-plan__tools button {
  border: 1px solid #e5e7eb;
  background: #fff;
  color: #6b7280;
  font: inherit;
  cursor: pointer;
}
.classroom-interaction-plan__library button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border-radius: 999px;
  padding: 6px 12px;
  font-size: 13px;
}
.classroom-interaction-plan__library button.is-add {
  border-color: #bfdbfe;
  color: #2563eb;
}
.classroom-interaction-plan__library button:disabled {
  cursor: default;
}
.classroom-interaction-plan__order {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.classroom-interaction-plan__order li {
  display: grid;
  grid-template-columns: 16px 28px minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
  border: 1px solid #e5e7eb;
  border-radius: 16px;
  background: #fff;
  padding: 12px;
  cursor: grab;
}
.classroom-interaction-plan__grip {
  color: #d1d5db;
}
.classroom-interaction-plan__index {
  display: inline-flex;
  width: 28px;
  height: 28px;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 13px;
  font-weight: 700;
}
.classroom-interaction-plan__tools {
  display: flex;
  gap: 6px;
}
.classroom-interaction-plan__tools button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 28px;
  border-radius: 8px;
  padding: 0 8px;
  font-size: 12px;
}
.classroom-interaction-plan__tools button:disabled {
  opacity: 0.35;
  cursor: default;
}
.classroom-interaction-plan__notes {
  display: block;
  margin-top: 18px;
}
.classroom-interaction-plan__notes span {
  font-size: 15px;
  font-weight: 700;
}
.classroom-interaction-plan__notes textarea {
  display: block;
  width: 100%;
  margin-top: 8px;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  background: #fff;
  color: #111827;
  font: inherit;
  font-size: 14px;
  line-height: 1.5;
  padding: 12px 14px;
  resize: vertical;
  outline: none;
}
.classroom-interaction-plan__notes textarea:focus {
  border-color: #93c5fd;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.16);
}
</style>

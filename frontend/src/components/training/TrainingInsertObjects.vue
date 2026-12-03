<script setup lang="ts">
import { shallowRef } from 'vue'

import { ElButton } from 'element-plus'

import { Calendar, Clock, Hash, MessageSquareText, Shapes, Table2 } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  INSERT_SHAPE_FORMS,
  type InsertShapeForm,
  insertShapeLabelKey,
} from '@/config/trainingInsert'
import { shapePath } from '@/config/trainingShapes'
import type { TrainingInsertField } from '@/types/training'

const emit = defineEmits<{
  shape: [form: InsertShapeForm]
  table: [size: { rows: number; cols: number }]
  field: [field: TrainingInsertField]
  comment: []
}>()

const { t } = useLanguage()
const shapeOpen = shallowRef(false)
const tableOpen = shallowRef(false)
const hoverCol = shallowRef(0)
const hoverRow = shallowRef(0)

const TABLE_COLS = 5
const TABLE_ROWS = 4

function closeMenus(): void {
  shapeOpen.value = false
  tableOpen.value = false
}

function toggleShape(): void {
  const next = !shapeOpen.value
  closeMenus()
  shapeOpen.value = next
}

function toggleTable(): void {
  const next = !tableOpen.value
  closeMenus()
  hoverCol.value = 0
  hoverRow.value = 0
  tableOpen.value = next
}

function pickShape(form: InsertShapeForm): void {
  closeMenus()
  emit('shape', form)
}

function hoverCell(index: number): void {
  hoverCol.value = (index % TABLE_COLS) + 1
  hoverRow.value = Math.floor(index / TABLE_COLS) + 1
}

function clearHover(): void {
  hoverCol.value = 0
  hoverRow.value = 0
}

function pickTable(): void {
  const cols = hoverCol.value || 1
  const rows = hoverRow.value || 1
  closeMenus()
  emit('table', { rows, cols })
}

function cellOn(index: number): boolean {
  const col = (index % TABLE_COLS) + 1
  const row = Math.floor(index / TABLE_COLS) + 1
  return col <= hoverCol.value && row <= hoverRow.value
}
</script>

<template>
  <div
    class="builder-toolbar__menu"
    @click.stop
  >
    <ElButton
      size="small"
      class="admin-swiss-btn"
      :class="{ 'is-on': shapeOpen }"
      @click="toggleShape"
    >
      <Shapes
        class="builder-ribbon__icon"
        aria-hidden="true"
      />
      <I18nText k="training.builder.insertShape" />
    </ElButton>
    <div
      v-if="shapeOpen"
      class="builder-toolbar__sheet insert-objects__shapes"
    >
      <button
        v-for="form in INSERT_SHAPE_FORMS"
        :key="form"
        type="button"
        class="insert-objects__shape"
        :title="t(insertShapeLabelKey(form))"
        @click="pickShape(form)"
      >
        <svg
          class="insert-objects__glyph"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <path :d="shapePath(form, 18)" />
        </svg>
        <span><I18nText :k="insertShapeLabelKey(form)" /></span>
      </button>
    </div>
  </div>
  <div
    class="builder-toolbar__menu"
    @click.stop
  >
    <ElButton
      size="small"
      class="admin-swiss-btn"
      :class="{ 'is-on': tableOpen }"
      @click="toggleTable"
    >
      <Table2
        class="builder-ribbon__icon"
        aria-hidden="true"
      />
      <I18nText k="training.builder.insertTable" />
    </ElButton>
    <div
      v-if="tableOpen"
      class="builder-toolbar__sheet"
    >
      <p class="insert-objects__grid-label">
        <template v-if="hoverCol && hoverRow">{{ `${hoverRow} × ${hoverCol}` }}</template
        ><I18nText
          v-else
          k="training.builder.insertTableGrid"
        />
      </p>
      <div
        class="insert-objects__grid"
        @mouseleave="clearHover"
      >
        <button
          v-for="index in TABLE_COLS * TABLE_ROWS"
          :key="index"
          type="button"
          class="insert-objects__cell"
          :class="{ 'is-on': cellOn(index - 1) }"
          @mouseenter="hoverCell(index - 1)"
          @click="pickTable"
        />
      </div>
    </div>
  </div>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    @click="emit('comment')"
  >
    <MessageSquareText
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.insertComment" />
  </ElButton>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    @click="emit('field', 'date')"
  >
    <Calendar
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.insertDate" />
  </ElButton>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    @click="emit('field', 'time')"
  >
    <Clock
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.insertTime" />
  </ElButton>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    @click="emit('field', 'slide')"
  >
    <Hash
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.insertSlideNumber" />
  </ElButton>
</template>

<style scoped src="./trainingBuilderRibbon.css"></style>

<style scoped>
.insert-objects__shapes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.15rem;
  min-width: 14rem;
}
.insert-objects__shape {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  border: 0;
  border-radius: 4px;
  background: transparent;
  padding: 0.28rem 0.35rem;
  color: #44403c;
  font-size: 12px;
  cursor: pointer;
  text-align: left;
}
.insert-objects__shape:hover {
  background: #f5f5f4;
}
.insert-objects__glyph {
  width: 16px;
  height: 14px;
  flex-shrink: 0;
  overflow: visible;
}
.insert-objects__glyph path {
  fill: #fff;
  stroke: #1c1917;
  stroke-width: 1.5px;
  vector-effect: non-scaling-stroke;
}
.insert-objects__grid-label {
  margin: 0 0 0.35rem;
  color: #57534e;
  font-size: 12px;
}
.insert-objects__grid {
  display: grid;
  grid-template-columns: repeat(5, 14px);
  gap: 3px;
}
.insert-objects__cell {
  width: 14px;
  height: 14px;
  border: 1px solid #d6d3d1;
  background: #fff;
  padding: 0;
  cursor: pointer;
}
.insert-objects__cell.is-on {
  border-color: #78716c;
  background: #e7e5e4;
}
</style>

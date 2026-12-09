<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

import {
  BetweenHorizontalEnd,
  BetweenHorizontalStart,
  BetweenVerticalEnd,
  BetweenVerticalStart,
  Minus,
  PanelTop,
  Plus,
  TableColumnsSplit,
  TableRowsSplit,
} from '@lucide/vue'

import TrainingMarkClose from '@/components/training/TrainingMarkClose.vue'
import TrainingMarkHandles from '@/components/training/TrainingMarkHandles.vue'
import TrainingTextColorField from '@/components/training/TrainingTextColorField.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  insertShapeBox,
  shadeTableCell,
  spliceTableShade,
  tableDeleteCol,
  tableDeleteRow,
  tableInsertCol,
  tableInsertRow,
  tableMatrix,
  tableShade,
  writeTableCell,
} from '@/config/trainingInsert'
import { bumpedTableTextSize, tableTextSize } from '@/config/trainingTableText'
import {
  TRAINING_TEXT_STROKE_NONE,
  type TextBoxEdge,
  clampTextHeight,
  clampTextWidth,
  normalizeTextHex,
  textBubbleHeight,
  textBubbleWidth,
} from '@/config/trainingTextBubbles'
import { textFontStack } from '@/config/trainingTextFormat'
import type { TrainingStepOverlay } from '@/types/training'

const props = defineProps<{
  overlay: TrainingStepOverlay
  editable?: boolean
  selected?: boolean
}>()

const emit = defineEmits<{
  drag: [event: PointerEvent]
  resize: [event: PointerEvent, edge: TextBoxEdge]
  edit: [text: string]
  rotate: [event: PointerEvent]
  select: [additive: boolean]
  close: []
  change: [patch: Partial<TrainingStepOverlay>]
}>()

const FILL_DEFAULT = '#ffffff'

const { t } = useLanguage()
const rootRef = ref<HTMLElement | null>(null)
const rows = computed(() => tableMatrix(props.overlay.text))
const at = ref({ row: 0, col: 0 })
const fillOpen = ref<'table' | 'cell' | null>(null)
const shade = computed(() => tableShade(props.overlay))
const cellShade = computed(() => shade.value[at.value.row]?.[at.value.col] || '')
const fill = computed(() => normalizeTextHex(props.overlay.ink, FILL_DEFAULT))
const size = computed(() => tableTextSize(props.overlay))
const tableStyle = computed(() => ({
  background: fill.value,
  fontSize: `${size.value}px`,
  fontFamily: textFontStack(props.overlay),
}))

watch(
  () => props.selected,
  (on) => {
    if (!on) fillOpen.value = null
  }
)

function commit(event: Event, row: number, col: number): void {
  const cell = event.target
  if (!(cell instanceof HTMLElement)) return
  const value = cell.innerText.replace(/\n/g, ' ')
  if (value === (rows.value[row]?.[col] ?? '')) return
  emit('edit', writeTableCell(props.overlay.text, row, col, value))
}

function cellAt(row: number, col: number): HTMLElement | null {
  return rootRef.value?.querySelector<HTMLElement>(`[data-cell="${row}-${col}"]`) ?? null
}

const stopEdit = eventBus.on('training:object_edit_requested', (payload) => {
  if (payload.id !== props.overlay.id) return
  const cell = at.value
  void focusCell(cell?.row ?? 0, cell?.col ?? 0)
})

onUnmounted(stopEdit)

async function focusCell(row: number, col: number): Promise<void> {
  await nextTick()
  const cell = cellAt(row, col)
  if (!cell) return
  cell.focus()
  const range = document.createRange()
  range.selectNodeContents(cell)
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(range)
}

function onCellPointer(event: PointerEvent): void {
  const additive = event.shiftKey || event.ctrlKey || event.metaKey
  if (additive || !props.selected) event.preventDefault()
  emit('select', additive)
}

function onFocus(row: number, col: number): void {
  at.value = { row, col }
  emit('select', false)
}

/** Grows or shrinks the box so rows / columns keep their size; shading moves along. */
function reshape(text: string, axis: 'row' | 'col', index: number, remove: boolean): void {
  const height = textBubbleHeight(props.overlay)
  const width = textBubbleWidth(props.overlay)
  const count = rows.value.length
  const cols = rows.value[0]?.length ?? 1
  const delta = remove ? -1 : 1
  const patch: Partial<TrainingStepOverlay> = {
    text,
    h: axis === 'row' ? clampTextHeight(height + (height / count) * delta) : height,
    w: axis === 'col' ? clampTextWidth(width + (width / cols) * delta) : width,
  }
  if (props.overlay.shade) patch.shade = spliceTableShade(shade.value, axis, index, remove)
  emit('change', patch)
}

function shadeCell(color: string): void {
  const value = color === TRAINING_TEXT_STROKE_NONE ? '' : color
  emit('change', { shade: shadeTableCell(props.overlay, at.value.row, at.value.col, value) })
}

function toggleFill(which: 'table' | 'cell'): void {
  fillOpen.value = fillOpen.value === which ? null : which
}

function addRow(below: boolean): void {
  const index = at.value.row + (below ? 1 : 0)
  const text = tableInsertRow(props.overlay.text, index)
  if (!text) return
  reshape(text, 'row', index, false)
  void focusCell(index, at.value.col)
}

function addCol(right: boolean): void {
  const index = at.value.col + (right ? 1 : 0)
  const text = tableInsertCol(props.overlay.text, index)
  if (!text) return
  reshape(text, 'col', index, false)
  void focusCell(at.value.row, index)
}

function dropRow(): void {
  const text = tableDeleteRow(props.overlay.text, at.value.row)
  if (!text) return
  reshape(text, 'row', at.value.row, true)
  at.value = { row: Math.max(0, at.value.row - 1), col: at.value.col }
}

function dropCol(): void {
  const text = tableDeleteCol(props.overlay.text, at.value.col)
  if (!text) return
  reshape(text, 'col', at.value.col, true)
  at.value = { row: at.value.row, col: Math.max(0, at.value.col - 1) }
}

function bumpSize(delta: number): void {
  emit('change', { size: bumpedTableTextSize(props.overlay, delta) })
}

/** Tab / Shift+Tab walk the cells; Tab in the last cell adds a row, like PowerPoint. */
function onCellKey(event: KeyboardEvent, row: number, col: number): void {
  const cell = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  if (event.key === 'Escape') {
    cell?.blur()
    return
  }
  const width = rows.value[0]?.length ?? 1
  const height = rows.value.length
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    if (row + 1 < height) void focusCell(row + 1, col)
    return
  }
  if (event.key !== 'Tab') return
  event.preventDefault()
  const flat = row * width + col + (event.shiftKey ? -1 : 1)
  if (flat < 0) return
  if (flat >= width * height) {
    cell?.blur()
    at.value = { row, col: 0 }
    addRow(true)
    return
  }
  void focusCell(Math.floor(flat / width), flat % width)
}
</script>

<template>
  <div
    ref="rootRef"
    class="insert-table"
    :class="{ 'is-selected': selected }"
    :style="insertShapeBox(overlay)"
    @pointerdown="emit('drag', $event)"
  >
    <div
      v-if="editable && selected"
      class="mark-bar"
      @pointerdown.stop
    >
      <button
        type="button"
        class="mark-bar__btn"
        :title="t('training.builder.tableRowAbove')"
        :aria-label="t('training.builder.tableRowAbove')"
        @click="addRow(false)"
      >
        <BetweenHorizontalStart />
      </button>
      <button
        type="button"
        class="mark-bar__btn"
        :title="t('training.builder.tableRowBelow')"
        :aria-label="t('training.builder.tableRowBelow')"
        @click="addRow(true)"
      >
        <BetweenHorizontalEnd />
      </button>
      <button
        type="button"
        class="mark-bar__btn"
        :title="t('training.builder.tableColLeft')"
        :aria-label="t('training.builder.tableColLeft')"
        @click="addCol(false)"
      >
        <BetweenVerticalStart />
      </button>
      <button
        type="button"
        class="mark-bar__btn"
        :title="t('training.builder.tableColRight')"
        :aria-label="t('training.builder.tableColRight')"
        @click="addCol(true)"
      >
        <BetweenVerticalEnd />
      </button>
      <button
        type="button"
        class="mark-bar__btn"
        :disabled="rows.length <= 1"
        :title="t('training.builder.tableRowDelete')"
        :aria-label="t('training.builder.tableRowDelete')"
        @click="dropRow"
      >
        <TableRowsSplit />
      </button>
      <button
        type="button"
        class="mark-bar__btn"
        :disabled="(rows[0]?.length ?? 1) <= 1"
        :title="t('training.builder.tableColDelete')"
        :aria-label="t('training.builder.tableColDelete')"
        @click="dropCol"
      >
        <TableColumnsSplit />
      </button>
      <span class="mark-bar__rule" />
      <button
        type="button"
        class="mark-bar__btn"
        :class="{ 'is-on': overlay.header }"
        :title="t('training.builder.tableHeader')"
        :aria-label="t('training.builder.tableHeader')"
        :aria-pressed="Boolean(overlay.header)"
        @click="emit('change', { header: !overlay.header })"
      >
        <PanelTop />
      </button>
      <TrainingTextColorField
        kind="stroke"
        :label="t('training.builder.tableFill')"
        :value="fill"
        :open="fillOpen === 'table'"
        @toggle="toggleFill('table')"
        @pick="emit('change', { ink: $event })"
      />
      <TrainingTextColorField
        kind="stroke"
        :label="t('training.builder.tableCellFill')"
        :value="cellShade || fill"
        :open="fillOpen === 'cell'"
        allow-none
        :none="!cellShade"
        @toggle="toggleFill('cell')"
        @pick="shadeCell"
      />
      <span class="mark-bar__rule" />
      <button
        type="button"
        class="mark-bar__btn"
        :title="t('training.builder.textSmaller')"
        :aria-label="t('training.builder.textSmaller')"
        @click="bumpSize(-1)"
      >
        <Minus />
      </button>
      <span class="mark-bar__size">{{ size }}</span>
      <button
        type="button"
        class="mark-bar__btn"
        :title="t('training.builder.textLarger')"
        :aria-label="t('training.builder.textLarger')"
        @click="bumpSize(1)"
      >
        <Plus />
      </button>
    </div>
    <table :style="tableStyle">
      <tbody>
        <tr
          v-for="(line, row) in rows"
          :key="row"
          :class="{ 'is-header': overlay.header && row === 0 }"
        >
          <td
            v-for="(cell, col) in line"
            :key="col"
            :data-cell="`${row}-${col}`"
            :style="shade[row]?.[col] ? { background: shade[row]?.[col] } : undefined"
            :contenteditable="Boolean(editable)"
            @pointerdown.stop="onCellPointer"
            @focus="onFocus(row, col)"
            @blur="commit($event, row, col)"
            @keydown="onCellKey($event, row, col)"
          >
            {{ cell }}
          </td>
        </tr>
      </tbody>
    </table>
    <TrainingMarkHandles
      v-if="editable && selected"
      rotatable
      @pick="(event, edge) => emit('resize', event, edge)"
      @turn="emit('rotate', $event)"
    />
    <TrainingMarkClose
      v-if="editable && selected"
      @close="emit('close')"
    />
  </div>
</template>

<style scoped>
.insert-table {
  position: absolute;
  z-index: 2;
  box-sizing: border-box;
  transform: translate(-50%, -50%) rotate(var(--mark-rot, 0deg));
}
.insert-table.is-selected {
  z-index: 4;
  outline: 1px solid #78716c;
  outline-offset: 2px;
}
.insert-table table {
  width: 100%;
  height: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}
.insert-table td {
  border: 1px solid #a8a29e;
  padding: 0.15rem 0.3rem;
  color: #1c1917;
  line-height: 1.3;
  vertical-align: top;
  outline: none;
  overflow-wrap: anywhere;
}
.insert-table td:focus {
  box-shadow: inset 0 0 0 1.5px #78716c;
}
.insert-table tr.is-header td {
  background: #e7e5e4;
  font-weight: 700;
}
</style>

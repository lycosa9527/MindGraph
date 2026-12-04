/**
 * Selection and editing for slide objects: click / Shift-click / marquee picking, groups,
 * dragging with smart guides (Alt skips snapping), keyboard shortcuts and the right-click menu.
 */
import { type Ref, computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import {
  builderCanPaint,
  builderPainterArm,
  builderPainting,
} from '@/composables/training/trainingBuilderPanels'
import { ensureOverlayId, removeCourseOverlay } from '@/composables/training/trainingBuilderSteps'
import {
  type MarkFormat,
  applyMarkFormat,
  canPaintFormat,
  pickMarkFormat,
} from '@/composables/training/trainingFormatPainter'
import {
  type MarkAlign,
  type MarkBounds,
  type MarkDistribute,
  type MarkOrder,
  alignMarks,
  canArrangeOverlay,
  distributeMarks,
  groupMarks,
  markBounds,
  reorderMarks,
  ungroupMarks,
  unionBounds,
  withGroupMates,
} from '@/composables/training/trainingMarkArrange'
import {
  canCopyOverlay,
  copyOverlays,
  hasCopiedOverlay,
  isTypingTarget,
  markKeyAction,
  nudgeOverlay,
  placeOverlayCopies,
} from '@/composables/training/trainingMarkKeys'
import { type SnapGuide, clampMoveToPage, snapMove } from '@/composables/training/trainingMarkSnap'
import {
  type ArrowHandle,
  moveArrowHandle,
  overlayClientPercent,
} from '@/composables/training/trainingOverlayDrag'
import { boxRatio, cropImageFrom } from '@/config/trainingImageMark'
import { resizeEmoji, resizeShapeCorner } from '@/config/trainingInsert'
import { editInMarkFrame, turnMark } from '@/config/trainingMarkRotate'
import { resizeRoleWidth } from '@/config/trainingRoles'
import {
  TEXT_BOX_EDGES,
  type TextBoxEdge,
  isBoxedMark,
  resizeTextBubbleFrom,
} from '@/config/trainingTextBubbles'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

export type MarkHandle =
  | ArrowHandle
  | 'body'
  | 'role-size'
  | 'shape-radius'
  | 'emoji-size'
  | 'rotate'
  | `box-${TextBoxEdge}`
  | `crop-${TextBoxEdge}`

export type MarkCommand =
  | 'cut'
  | 'copy'
  | 'paste'
  | 'duplicate'
  | 'delete'
  | 'selectAll'
  | 'group'
  | 'ungroup'
  | 'painter'
  | `order:${MarkOrder}`
  | `align:${MarkAlign}`
  | `distribute:${MarkDistribute}`

export interface StepMarkEditorProps {
  overlays: TrainingStepOverlay[]
  editable?: boolean
  step?: TrainingCourseStep
  selectedId?: string | null
}

interface DragRow {
  overlay: TrainingStepOverlay
  x?: number
  y?: number
  x2?: number
  y2?: number
}

interface DragState {
  index: number
  handle: MarkHandle
  from: { x: number; y: number }
  rows: DragRow[]
  box: MarkBounds | null
  others: MarkBounds[]
  ratio: number
}

const SELECTABLE = new Set([
  'text',
  'shape',
  'table',
  'image',
  'emoji',
  'arrow',
  'role',
  'spotlight',
  'topics',
])
const PAGE_CLASS = 'live-shell__main--slide'
export const MARK_CHROME = [
  '.text-bubble',
  '.insert-shape',
  '.insert-table',
  '.insert-image',
  '.mark-bar',
  '.step-marks__emoji',
  '.step-marks__role',
  '.step-marks__knob',
  '.step-marks__hit',
  '.training-spotlight__hole',
  '.training-spotlight__handle',
  '.mark-close',
  '.mark-menu',
  '.mark-painter-btn',
  '.training-stone-popper',
].join(', ')

export function useStepMarkEditor(
  props: StepMarkEditorProps,
  rootRef: Ref<HTMLElement | null>,
  emitSelect: (id: string) => void,
  emitAwake: () => void
) {
  const selectedIndex = ref<number | null>(null)
  const picked = shallowRef<TrainingStepOverlay[]>([])
  const guides = ref<SnapGuide[]>([])
  const marquee = ref<MarkBounds | null>(null)
  const menu = ref<{ x: number; y: number } | null>(null)
  /** Armed by the format painter: the next object clicked takes this format. */
  const painter = shallowRef<MarkFormat | null>(null)
  const painting = computed(() => painter.value !== null)
  let copiedFormat: MarkFormat | null = null
  let stageActive = false
  let drag: DragState | null = null
  let marqueeFrom: { x: number; y: number } | null = null

  function pickedRows(): TrainingStepOverlay[] {
    const rows = picked.value.filter((row) => props.overlays.includes(row))
    if (rows.length) return rows
    const lead = selectedIndex.value == null ? null : props.overlays[selectedIndex.value]
    return lead ? [lead] : []
  }

  const menuInfo = computed(() => {
    const rows = menu.value ? pickedRows() : []
    return {
      count: rows.length,
      grouped: rows.some((row) => row.group),
      canPaste: Boolean(menu.value && hasCopiedOverlay()),
      canPaint: rows.length === 1 && canPaintFormat(rows[0]),
    }
  })

  function isPicked(index: number): boolean {
    const row = props.overlays[index]
    return picked.value.length > 1 && Boolean(row) && picked.value.includes(row)
  }

  function setPicks(rows: TrainingStepOverlay[], lead: TrainingStepOverlay | null = null): void {
    picked.value = rows
    if (rows.length) stageActive = true
    const head = lead ?? rows[rows.length - 1] ?? null
    const index = head ? props.overlays.indexOf(head) : -1
    selectedIndex.value = index >= 0 ? index : null
    if (head && index >= 0) emitSelect(ensureOverlayId(head))
  }

  function clearPicks(): void {
    picked.value = []
    selectedIndex.value = null
  }

  async function repick(ids: string[]): Promise<void> {
    await nextTick()
    const rows = props.overlays.filter((row) => row.id && ids.includes(row.id))
    if (rows.length) setPicks(rows)
  }

  function paintFormat(rows: TrainingStepOverlay[], format: MarkFormat | null): void {
    if (!format) return
    let changed = false
    for (const row of rows) changed = applyMarkFormat(row, format) || changed
    if (changed) emitAwake()
  }

  function markSelected(index: number, additive = false): void {
    const overlay = props.overlays[index]
    if (!overlay) return
    if (painter.value) {
      paintFormat([overlay], painter.value)
      painter.value = null
    }
    const mates = withGroupMates(props.overlays, [overlay])
    if (additive) {
      const current = pickedRows()
      const on = current.includes(overlay)
      const next = on
        ? current.filter((row) => !mates.includes(row))
        : [...current, ...mates.filter((row) => !current.includes(row))]
      if (!next.length) clearPicks()
      else setPicks(next, on ? null : overlay)
      return
    }
    if (picked.value.length > 1 && picked.value.includes(overlay)) {
      setPicks(picked.value, overlay)
      return
    }
    setPicks(mates, overlay)
  }

  function selectOverlay(overlay: TrainingStepOverlay): void {
    const index = props.overlays.indexOf(overlay)
    if (index >= 0) markSelected(index)
    else clearPicks()
  }

  watch(
    () => props.selectedId,
    (id) => {
      if (!id) {
        clearPicks()
        return
      }
      const index = props.overlays.findIndex((row) => row.id === id)
      if (index < 0) {
        clearPicks()
        return
      }
      selectedIndex.value = index
      if (!picked.value.includes(props.overlays[index])) picked.value = [props.overlays[index]]
    }
  )

  watch(
    () => props.overlays.length,
    (length, previous) => {
      if (!props.editable || length <= (previous ?? 0)) return
      const last = props.overlays[length - 1]
      if (!last || !SELECTABLE.has(last.kind) || picked.value.includes(last)) return
      picked.value = [last]
      selectedIndex.value = length - 1
      stageActive = true
      emitSelect(ensureOverlayId(last))
    }
  )

  function removeMark(overlay: TrainingStepOverlay): void {
    const step = props.step
    if (!props.editable || !step || !removeCourseOverlay(step, overlay)) return
    clearPicks()
    emitAwake()
  }

  /** Drops an object without touching what else is selected (an emptied text box). */
  function discardMark(overlay: TrainingStepOverlay): void {
    const step = props.step
    const ids = pickedRows()
      .filter((row) => row !== overlay)
      .map((row) => ensureOverlayId(row))
    if (!props.editable || !step || !removeCourseOverlay(step, overlay)) return
    emitAwake()
    if (!ids.length) clearPicks()
    else void repick(ids)
  }

  function removePicked(rows: TrainingStepOverlay[]): void {
    const step = props.step
    if (!step) return
    let removed = false
    for (const row of rows) removed = removeCourseOverlay(step, row) || removed
    clearPicks()
    if (removed) emitAwake()
  }

  function placeCopies(sources: TrainingStepOverlay[] | null): void {
    if (!props.step) return
    const copies = placeOverlayCopies(props.step, sources)
    if (!copies.length) return
    emitAwake()
    void repick(copies.map((row) => ensureOverlayId(row)))
  }

  function moveBy(rows: TrainingStepOverlay[], dx: number, dy: number): void {
    const box = unionBounds(rows.map(markBounds))
    const move = box ? clampMoveToPage(box, dx, dy) : { dx, dy }
    for (const row of rows) nudgeOverlay(row, move.dx, move.dy)
  }

  function runArrange(command: MarkCommand, rows: TrainingStepOverlay[]): boolean {
    const [verb, how] = command.split(':')
    if (verb === 'align') alignMarks(rows, how as MarkAlign)
    else if (verb === 'distribute') distributeMarks(rows, how as MarkDistribute)
    else if (verb === 'order' && props.step) {
      const ids = rows.map((row) => ensureOverlayId(row))
      if (!reorderMarks(props.step, rows, how as MarkOrder)) return false
      void repick(ids)
    } else return false
    return true
  }

  function runCommand(command: MarkCommand): void {
    menu.value = null
    if (!props.editable) return
    const rows = pickedRows()
    if (command === 'paste') {
      if (hasCopiedOverlay()) placeCopies(null)
      return
    }
    if (command === 'selectAll') {
      setPicks(props.overlays.filter(canArrangeOverlay))
      return
    }
    if (!rows.length) return
    if (command === 'painter') {
      copiedFormat = pickMarkFormat(rows[0])
      painter.value = copiedFormat
    } else if (command === 'delete') removePicked(rows)
    else if (command === 'copy' || command === 'cut') {
      if (!copyOverlays(rows, props.step ?? null)) return
      if (command === 'cut') removePicked(rows.filter(canCopyOverlay))
    } else if (command === 'duplicate') placeCopies(rows)
    else if (command === 'group') {
      if (groupMarks(rows)) emitAwake()
    } else if (command === 'ungroup') {
      if (ungroupMarks(rows)) emitAwake()
    } else if (runArrange(command, rows)) emitAwake()
  }

  function onKey(event: KeyboardEvent): void {
    if (!props.editable || isTypingTarget(event.target)) return
    if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return
    const action = markKeyAction(event)
    if (!action) return
    if (action.kind === 'paste') {
      if (!stageActive || !props.step || !hasCopiedOverlay()) return
      event.preventDefault()
      runCommand('paste')
      return
    }
    if (action.kind === 'selectAll') {
      if (!stageActive) return
      event.preventDefault()
      runCommand('selectAll')
      return
    }
    if (action.kind === 'deselect' && painter.value) {
      painter.value = null
      return
    }
    const rows = pickedRows()
    if (!rows.length) return
    if (action.kind === 'deselect') {
      clearPicks()
      return
    }
    if (action.kind === 'copyFormat' || action.kind === 'pasteFormat') {
      event.preventDefault()
      if (action.kind === 'copyFormat') copiedFormat = pickMarkFormat(rows[0])
      else paintFormat(rows, copiedFormat)
      return
    }
    if (action.kind === 'nudge') {
      event.preventDefault()
      moveBy(rows, action.dx, action.dy)
      return
    }
    if (
      (action.kind === 'copy' || action.kind === 'cut' || action.kind === 'duplicate') &&
      !rows.some(canCopyOverlay)
    ) {
      return
    }
    event.preventDefault()
    runCommand(action.kind === 'order' ? `order:${action.how}` : action.kind)
  }

  function isPageBackground(target: Element): boolean {
    const stage = rootRef.value?.parentElement
    return Boolean(stage?.contains(target) && target.classList.contains(PAGE_CLASS))
  }

  function onMarqueeMove(event: PointerEvent): void {
    if (!marqueeFrom || !rootRef.value) return
    const at = overlayClientPercent(rootRef.value, event.clientX, event.clientY)
    marquee.value = {
      left: Math.min(marqueeFrom.x, at.x),
      top: Math.min(marqueeFrom.y, at.y),
      right: Math.max(marqueeFrom.x, at.x),
      bottom: Math.max(marqueeFrom.y, at.y),
    }
  }

  function stopMarquee(): void {
    window.removeEventListener('pointermove', onMarqueeMove)
    window.removeEventListener('pointerup', onMarqueeUp)
    marqueeFrom = null
    marquee.value = null
  }

  function onMarqueeUp(): void {
    const area = marquee.value
    stopMarquee()
    if (!area || area.right - area.left < 0.5 || area.bottom - area.top < 0.5) return
    const inside = props.overlays.filter((row) => {
      if (!canArrangeOverlay(row)) return false
      const box = markBounds(row)
      return (
        box.left >= area.left &&
        box.right <= area.right &&
        box.top >= area.top &&
        box.bottom <= area.bottom
      )
    })
    if (inside.length) setPicks(withGroupMates(props.overlays, inside))
  }

  function onDocPointer(event: PointerEvent): void {
    const target = event.target
    if (!(target instanceof Element)) return
    if (!target.closest('.mark-menu')) menu.value = null
    if (target.closest(MARK_CHROME)) {
      stageActive = true
      return
    }
    stageActive = Boolean(rootRef.value?.parentElement?.contains(target))
    painter.value = null
    clearPicks()
    if (!props.editable || event.button !== 0 || !rootRef.value || !isPageBackground(target)) {
      return
    }
    marqueeFrom = overlayClientPercent(rootRef.value, event.clientX, event.clientY)
    window.addEventListener('pointermove', onMarqueeMove)
    window.addEventListener('pointerup', onMarqueeUp)
  }

  function openMenu(index: number | null, event: MouseEvent): void {
    if (!props.editable || isTypingTarget(event.target)) return
    event.preventDefault()
    stageActive = true
    if (index != null) {
      const overlay = props.overlays[index]
      if (!overlay || !SELECTABLE.has(overlay.kind)) return
      if (!pickedRows().includes(overlay)) markSelected(index)
    }
    menu.value = { x: event.clientX, y: event.clientY }
  }

  function onDocContext(event: MouseEvent): void {
    const target = event.target
    if (!(target instanceof Element) || !isPageBackground(target)) return
    clearPicks()
    openMenu(null, event)
  }

  function startDrag(index: number, event: PointerEvent, handle: MarkHandle = 'body'): void {
    if (!props.editable) return
    event.preventDefault()
    event.stopPropagation()
    menu.value = null
    const overlay = props.overlays[index]
    if (!overlay || !rootRef.value) return
    const additive = event.shiftKey || event.ctrlKey || event.metaKey
    if (SELECTABLE.has(overlay.kind)) markSelected(index, additive && handle === 'body')
    else clearPicks()
    if (event.button !== 0 || (additive && !pickedRows().includes(overlay))) return
    const rows = handle === 'body' && pickedRows().includes(overlay) ? pickedRows() : [overlay]
    drag = {
      index,
      handle,
      from: overlayClientPercent(rootRef.value, event.clientX, event.clientY),
      rows: rows.map((row) => ({ overlay: row, x: row.x, y: row.y, x2: row.x2, y2: row.y2 })),
      box: unionBounds(rows.map(markBounds)),
      others: props.overlays
        .filter((row) => canArrangeOverlay(row) && !rows.includes(row))
        .map(markBounds),
      ratio: isBoxedMark(overlay) ? boxRatio(overlay) : 1,
    }
    const current = event.currentTarget
    const insideRoot = current instanceof Node && rootRef.value.contains(current)
    const capture = !insideRoot && current instanceof HTMLElement ? current : rootRef.value
    capture.setPointerCapture(event.pointerId)
  }

  /** Shift keeps proportions; a picture's corners always do, like PowerPoint. */
  function lockedRatio(overlay: TrainingStepOverlay, edge: TextBoxEdge, shift: boolean) {
    if (!drag) return null
    const corner = edge.length === 2
    return shift || (overlay.kind === 'image' && corner) ? drag.ratio : null
  }

  function resizeDrag(
    overlay: TrainingStepOverlay,
    handle: MarkHandle,
    at: { x: number; y: number },
    shift: boolean
  ) {
    const { x, y } = at
    if (handle === 'rotate' && isBoxedMark(overlay)) {
      turnMark(overlay, x, y, shift)
      return
    }
    const edge = TEXT_BOX_EDGES.find((row) => handle === `box-${row}`)
    if (edge) {
      const ratio = lockedRatio(overlay, edge, shift)
      editInMarkFrame(overlay, x, y, (lx, ly) => resizeTextBubbleFrom(overlay, edge, lx, ly, ratio))
      return
    }
    const cropEdge = TEXT_BOX_EDGES.find((row) => handle === `crop-${row}`)
    if (cropEdge && overlay.kind === 'image') {
      editInMarkFrame(overlay, x, y, (lx, ly) => cropImageFrom(overlay, cropEdge, lx, ly))
      return
    }
    if (overlay.kind === 'arrow' && (handle === 'start' || handle === 'end')) {
      moveArrowHandle(overlay, handle, x, y)
    } else if (overlay.kind === 'role' && handle === 'role-size') resizeRoleWidth(overlay, x)
    else if (overlay.kind === 'shape' && handle === 'shape-radius') resizeShapeCorner(overlay, x)
    else if (overlay.kind === 'emoji' && handle === 'emoji-size') resizeEmoji(overlay, x, y)
  }

  function moveDrag(event: PointerEvent): void {
    if (!drag || !rootRef.value) return
    const overlay = props.overlays[drag.index]
    if (!overlay) return
    const next = overlayClientPercent(rootRef.value, event.clientX, event.clientY)
    if (drag.handle !== 'body') {
      resizeDrag(overlay, drag.handle, next, event.shiftKey)
      return
    }
    let move = { dx: next.x - drag.from.x, dy: next.y - drag.from.y }
    guides.value = []
    if (drag.box) {
      if (!event.altKey) {
        const snapped = snapMove(drag.box, drag.others, move.dx, move.dy)
        guides.value = snapped.guides
        move = snapped
      }
      move = clampMoveToPage(drag.box, move.dx, move.dy)
    }
    for (const row of drag.rows) {
      row.overlay.x = row.x
      row.overlay.y = row.y
      if (row.overlay.kind === 'arrow') {
        row.overlay.x2 = row.x2
        row.overlay.y2 = row.y2
      }
      nudgeOverlay(row.overlay, move.dx, move.dy)
    }
  }

  function endDrag(): void {
    drag = null
    guides.value = []
  }

  watch(builderPainterArm, () => {
    if (!props.editable) return
    if (painter.value) painter.value = null
    else runCommand('painter')
  })

  watch(
    () => [props.editable, painting.value, picked.value, selectedIndex.value] as const,
    ([editable]) => {
      if (!editable) return
      const rows = pickedRows()
      builderPainting.value = painting.value
      builderCanPaint.value = rows.length === 1 && canPaintFormat(rows[0])
    }
  )

  onMounted(() => {
    document.addEventListener('pointerdown', onDocPointer)
    document.addEventListener('contextmenu', onDocContext)
    window.addEventListener('keydown', onKey)
  })

  onUnmounted(() => {
    document.removeEventListener('pointerdown', onDocPointer)
    document.removeEventListener('contextmenu', onDocContext)
    window.removeEventListener('keydown', onKey)
    stopMarquee()
  })

  return {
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
  }
}

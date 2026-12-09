/**
 * Selection and editing for slide objects: click / Shift-click / marquee picking, groups,
 * dragging with smart guides (Alt skips snapping), keyboard shortcuts and the right-click menu.
 */
import { type Ref, computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { diagramFrameSelected } from '@/composables/training/diagramBoxPick'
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
  dropLoneGroups,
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
  toggleMarkStyle,
} from '@/composables/training/trainingMarkKeys'
import { canEditMarkText, markMenuFlags } from '@/composables/training/trainingMarkMenu'
import { type MarkHandle, resizeMarkFrom } from '@/composables/training/trainingMarkResize'
import { type SnapGuide, clampMoveToPage, snapMove } from '@/composables/training/trainingMarkSnap'
import { overlayClientPercent } from '@/composables/training/trainingOverlayDrag'
import { useStepMarkMarquee } from '@/composables/training/useStepMarkMarquee'
import { boxRatio } from '@/config/trainingImageMark'
import { isBoxedMark } from '@/config/trainingTextBubbles'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

/** True while a slide object is the selection, so Delete removes it and not the diagram. */
export const trainingMarkHasSelection = shallowRef(false)

let releaseMarks: (() => void) | null = null

/** Drop the slide-object selection when the diagram frame becomes the selection. */
export function deselectTrainingMarks(): void {
  releaseMarks?.()
}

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
  | 'edit'
  | 'format'
  | 'animate'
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
  press: { x: number; y: number }
  moved: boolean
  /** Shift / Ctrl on a picked object: a click takes it out, a Ctrl-drag copies it. */
  toggle: boolean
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
const MARK_CHROME = [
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
  '.step-marks__topics',
  '.mark-close',
  '.mark-menu',
  '.training-stone-popper',
].join(', ')
/** Clicks here work on the selection (ribbon, side panes, pickers), so they keep it. */
const KEEPS_SELECTION = ['.builder-ribbon', '.side-column', '.el-popper', '.el-overlay'].join(', ')
/** Pixels a press must travel before it counts as a drag, so a click never moves an object. */
const DRAG_SLOP = 3

export function useStepMarkEditor(
  props: StepMarkEditorProps,
  rootRef: Ref<HTMLElement | null>,
  emitSelect: (id: string | null) => void,
  emitAwake: () => void
) {
  const selectedIndex = ref<number | null>(null)
  const picked = shallowRef<TrainingStepOverlay[]>([])
  const guides = ref<SnapGuide[]>([])
  const menu = ref<{ x: number; y: number } | null>(null)
  /** Armed by the format painter: the next object clicked takes this format. */
  const painter = shallowRef<MarkFormat | null>(null)
  const painting = computed(() => painter.value !== null)
  let copiedFormat: MarkFormat | null = null
  let stageActive = false
  let drag: DragState | null = null
  /** The id this editor last reported, so a deselect clears only its own selection. */
  let ownedId: string | null = null

  function announce(id: string): void {
    ownedId = id
    emitSelect(id)
  }

  function pickedRows(): TrainingStepOverlay[] {
    const rows = picked.value.filter((row) => props.overlays.includes(row))
    if (rows.length) return rows
    const lead = selectedIndex.value == null ? null : props.overlays[selectedIndex.value]
    return lead ? [lead] : []
  }

  const menuInfo = computed(() =>
    markMenuFlags(menu.value ? pickedRows() : [], Boolean(menu.value && hasCopiedOverlay()))
  )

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
    if (head && index >= 0) announce(ensureOverlayId(head))
    if (rows.length) diagramFrameSelected.value = false
  }

  function clearPicks(): void {
    const had = picked.value.length > 0 || selectedIndex.value != null
    picked.value = []
    selectedIndex.value = null
    const owned = ownedId
    ownedId = null
    if (had && owned && props.selectedId === owned) emitSelect(null)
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
      ownedId = id
      if (!picked.value.includes(props.overlays[index])) picked.value = [props.overlays[index]]
    }
  )

  // Undo and redo swap in copies of the objects; keep the same ones selected.
  watch(
    () => props.overlays,
    (next, previous) => {
      const lead = selectedIndex.value == null ? null : previous?.[selectedIndex.value]
      if (!picked.value.length && !lead) return
      const live = (row: TrainingStepOverlay): TrainingStepOverlay | undefined =>
        next.includes(row) ? row : next.find((item) => Boolean(row.id) && item.id === row.id)
      picked.value = picked.value
        .map(live)
        .filter((row): row is TrainingStepOverlay => Boolean(row))
      const head = (lead && live(lead)) || picked.value[picked.value.length - 1]
      selectedIndex.value = head ? next.indexOf(head) : null
    }
  )

  // A newly inserted object becomes the selection; switching slides selects nothing.
  // Undo can bring an object back mid-list, so the pick is the new row, not the last one.
  watch(
    () => [props.step, [...props.overlays]] as const,
    ([step, rows], [previousStep, previousRows]) => {
      if (!props.editable || step !== previousStep || rows.length !== previousRows.length + 1)
        return
      const before = new Set(previousRows)
      const added = rows.filter((row) => !before.has(row))
      const fresh = added.length === 1 ? added[0] : undefined
      if (!fresh || !SELECTABLE.has(fresh.kind) || picked.value.includes(fresh)) return
      picked.value = [fresh]
      selectedIndex.value = rows.indexOf(fresh)
      stageActive = true
      announce(ensureOverlayId(fresh))
    }
  )

  function removeMark(overlay: TrainingStepOverlay): void {
    const step = props.step
    if (!props.editable || !step || !removeCourseOverlay(step, overlay)) return
    dropLoneGroups(step)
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
    dropLoneGroups(step)
    emitAwake()
    if (!ids.length) clearPicks()
    else void repick(ids)
  }

  function removePicked(rows: TrainingStepOverlay[]): void {
    const step = props.step
    if (!step) return
    let removed = false
    for (const row of rows) removed = removeCourseOverlay(step, row) || removed
    if (removed) dropLoneGroups(step)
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
    if (command === 'animate') {
      for (const row of rows) {
        if (row.kind === 'topics') continue
        eventBus.emit('training:anim_target_requested', { id: ensureOverlayId(row), label: '' })
      }
      return
    }
    if (command === 'edit' || command === 'format') {
      const row = rows[0]
      if (!row) return
      const id = ensureOverlayId(row)
      if (command === 'format') {
        announce(id)
        return
      }
      eventBus.emit('training:object_edit_requested', { id })
      return
    }
    if (command === 'paste') {
      if (hasCopiedOverlay()) placeCopies(null)
      return
    }
    if (command === 'selectAll') {
      setPicks(props.overlays.filter(canArrangeOverlay))
      return
    }
    if (command === 'painter' && painter.value) {
      painter.value = null
      return
    }
    if (!rows.length) return
    if (command === 'painter') {
      copiedFormat = pickMarkFormat(rows[0])
      painter.value = copiedFormat
    } else if (command === 'delete') removePicked(rows)
    else if (command === 'copy' || command === 'cut') {
      if (!copyOverlays(rows, props.step ?? null, command === 'cut')) return
      if (command === 'cut') removePicked(rows.filter(canCopyOverlay))
    } else if (command === 'duplicate') placeCopies(rows)
    else if (command === 'group') {
      if (groupMarks(rows)) emitAwake()
    } else if (command === 'ungroup') {
      if (ungroupMarks(rows)) emitAwake()
    } else if (runArrange(command, rows)) emitAwake()
  }

  function onKey(event: KeyboardEvent): void {
    if (!props.editable) return
    if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return
    const action = markKeyAction(event)
    if (!action) return
    if (action.kind === 'style') {
      const inMark = event.target instanceof Node && Boolean(rootRef.value?.contains(event.target))
      if ((isTypingTarget(event.target) || !stageActive) && !inMark) return
      if (!toggleMarkStyle(pickedRows(), action.style)) return
      event.preventDefault()
      emitAwake()
      return
    }
    if (isTypingTarget(event.target)) return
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
    if (action.kind === 'deselect' && (menu.value || painter.value)) {
      if (menu.value) menu.value = null
      else painter.value = null
      return
    }
    if (action.kind === 'cycle') {
      if (!stageActive) return
      event.preventDefault()
      cyclePick(action.back)
      return
    }
    const rows = pickedRows()
    if (!rows.length) return
    if (action.kind === 'deselect') {
      clearPicks()
      return
    }
    if (action.kind === 'edit') {
      if (!stageActive || rows.length !== 1 || !canEditMarkText(rows[0])) return
      event.preventDefault()
      runCommand('edit')
      return
    }
    if (action.kind === 'copyFormat' || action.kind === 'pasteFormat') {
      event.preventDefault()
      if (action.kind === 'copyFormat') copiedFormat = pickMarkFormat(rows[0]) ?? copiedFormat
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

  /** Tab walks the objects in layer order, as PowerPoint does. A group is one stop. */
  function cyclePick(back: boolean): void {
    const rows = props.overlays.filter((row) => SELECTABLE.has(row.kind))
    const stops = rows.filter(
      (row, index) => !row.group || rows.findIndex((other) => other.group === row.group) === index
    )
    if (!stops.length) return
    const lead = selectedIndex.value == null ? null : props.overlays[selectedIndex.value]
    const stopOf = lead?.group ? stops.find((row) => row.group === lead.group) : lead
    const at = stopOf ? stops.indexOf(stopOf) : -1
    const next =
      at < 0 ? (back ? stops.length - 1 : 0) : (at + (back ? -1 : 1) + stops.length) % stops.length
    const stop = stops[next]
    setPicks(withGroupMates(props.overlays, [stop]), stop)
  }

  const { marquee, startMarquee, stopMarquee } = useStepMarkMarquee({
    rootRef,
    overlays: () => props.overlays,
    picked: pickedRows,
    setPicks,
  })

  function isPageBackground(target: Element): boolean {
    const stage = rootRef.value?.parentElement
    return Boolean(stage?.contains(target) && target.classList.contains(PAGE_CLASS))
  }

  function onDocPointer(event: PointerEvent): void {
    const target = event.target
    if (!(target instanceof Element)) return
    if (!target.closest('.mark-menu')) menu.value = null
    if (target.closest(MARK_CHROME)) {
      stageActive = true
      return
    }
    if (target.closest(KEEPS_SELECTION)) {
      stageActive = false
      return
    }
    stageActive = Boolean(rootRef.value?.parentElement?.contains(target))
    painter.value = null
    const page = Boolean(props.editable) && event.button === 0 && isPageBackground(target)
    const adds = page && (event.shiftKey || event.ctrlKey || event.metaKey)
    if (!adds) clearPicks()
    if (page) startMarquee(event, adds)
  }

  function openMenu(index: number | null, event: MouseEvent): void {
    if (!props.editable) return
    const target = event.target
    const inside = target instanceof Node && Boolean(rootRef.value?.contains(target))
    const typing = !inside || document.activeElement === target
    if (typing && isTypingTarget(target)) return
    event.preventDefault()
    event.stopPropagation()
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
    const toggle = additive && handle === 'body' && pickedRows().includes(overlay)
    if (!SELECTABLE.has(overlay.kind)) clearPicks()
    else if (!toggle) markSelected(index, additive && handle === 'body')
    if (event.button !== 0 || (additive && !pickedRows().includes(overlay))) return
    const rows = handle === 'body' && pickedRows().includes(overlay) ? pickedRows() : [overlay]
    drag = {
      index,
      handle,
      from: overlayClientPercent(rootRef.value, event.clientX, event.clientY),
      press: { x: event.clientX, y: event.clientY },
      moved: false,
      toggle,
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

  function moveDrag(event: PointerEvent): void {
    if (!drag || !rootRef.value) return
    const overlay = props.overlays[drag.index]
    if (!overlay) return
    if (!drag.moved) {
      const travel = Math.hypot(event.clientX - drag.press.x, event.clientY - drag.press.y)
      if (travel < DRAG_SLOP) return
      drag.moved = true
    }
    const next = overlayClientPercent(rootRef.value, event.clientX, event.clientY)
    if (drag.handle !== 'body') {
      resizeMarkFrom(overlay, drag.handle, {
        at: next,
        shift: event.shiftKey,
        fromCenter: event.ctrlKey || event.metaKey,
        ratio: drag.ratio,
      })
      return
    }
    let move = { dx: next.x - drag.from.x, dy: next.y - drag.from.y }
    const axis = event.shiftKey ? (Math.abs(move.dx) >= Math.abs(move.dy) ? 'x' : 'y') : null
    if (axis) move = axis === 'x' ? { dx: move.dx, dy: 0 } : { dx: 0, dy: move.dy }
    guides.value = []
    if (drag.box) {
      if (!event.altKey) {
        const snapped = snapMove(drag.box, drag.others, move.dx, move.dy)
        guides.value = snapped.guides
        move = { dx: axis === 'y' ? 0 : snapped.dx, dy: axis === 'x' ? 0 : snapped.dy }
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

  function endDrag(event?: PointerEvent): void {
    const done = drag
    drag = null
    guides.value = []
    if (!done) return
    if (done.toggle && !done.moved) markSelected(done.index, true)
    const copy = event?.type === 'pointerup' && (event.ctrlKey || event.metaKey)
    if (copy && done.moved && done.handle === 'body') dropCopies(done.rows)
  }

  /** Ctrl-drag: the copies land where the drag ended and the originals go back. */
  function dropCopies(rows: DragRow[]): void {
    const copied = rows.filter((row) => canCopyOverlay(row.overlay))
    if (!props.step || !copied.length) return
    const landed = copied.map(
      (row) => JSON.parse(JSON.stringify(row.overlay)) as TrainingStepOverlay
    )
    for (const row of copied) {
      row.overlay.x = row.x
      row.overlay.y = row.y
      if (row.overlay.kind === 'arrow') {
        row.overlay.x2 = row.x2
        row.overlay.y2 = row.y2
      }
    }
    const copies = placeOverlayCopies(props.step, landed, true)
    if (!copies.length) return
    emitAwake()
    void repick(copies.map((row) => ensureOverlayId(row)))
  }

  watch(builderPainterArm, () => {
    if (props.editable) runCommand('painter')
  })

  const release = (): void => {
    menu.value = null
    clearPicks()
  }

  // Only the editable slide owns the shared selection flags; thumbnails never touch them.
  watch(
    () => [props.editable, painting.value, picked.value, selectedIndex.value] as const,
    ([editable]) => {
      if (!editable) {
        if (releaseMarks !== release) return
        releaseMarks = null
        trainingMarkHasSelection.value = false
        return
      }
      releaseMarks = release
      const rows = pickedRows()
      trainingMarkHasSelection.value = rows.length > 0
      builderPainting.value = painting.value
      builderCanPaint.value = rows.length === 1 && canPaintFormat(rows[0])
    },
    { immediate: true }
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
    if (releaseMarks === release) {
      releaseMarks = null
      trainingMarkHasSelection.value = false
    }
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

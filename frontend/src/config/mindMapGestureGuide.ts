import { CANVAS_INPUT_MODES } from '@/config/canvasInputMode'
import type { CanvasInputMode } from '@/config/canvasInputMode'

/** Mind-map canvas gesture guide rows. The card shows the active segment only. */

export type MindMapGestureGuideRow = {
  id: string
  labelKey: string
  hintKey: string
  hintKeyByMode?: Partial<Record<CanvasInputMode, string>>
  modes: readonly CanvasInputMode[]
}

const ALL_MODES: readonly CanvasInputMode[] = CANVAS_INPUT_MODES
const SLASH_MODES: readonly CanvasInputMode[] = ['mouse', 'board']
const BOARD_ONLY: readonly CanvasInputMode[] = ['board']
/** Double-click or double-tap on empty canvas fits the view. Mouse mode leaves fit on the toolbar. */
const TOUCH_FIT_MODES: readonly CanvasInputMode[] = ['laptop', 'mobile', 'board']

export const MIND_MAP_GESTURE_GUIDE_ROWS: MindMapGestureGuideRow[] = [
  {
    id: 'tap',
    labelKey: 'canvas.gestureGuide.tap',
    hintKey: 'canvas.gestureGuide.tapHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.tapHintMouse',
      laptop: 'canvas.gestureGuide.tapHintLaptop',
    },
    modes: ALL_MODES,
  },
  {
    id: 'dragDrop',
    labelKey: 'canvas.gestureGuide.dragDrop',
    hintKey: 'canvas.gestureGuide.dragDropHintLaptop',
    hintKeyByMode: {
      mobile: 'canvas.gestureGuide.dragDropHintTouch',
      board: 'canvas.gestureGuide.dragDropHintTouch',
    },
    modes: ALL_MODES,
  },
  {
    id: 'boxSelect',
    labelKey: 'canvas.gestureGuide.boxSelect',
    hintKey: 'canvas.gestureGuide.boxSelectHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.boxSelectHintCtrl',
      board: 'canvas.gestureGuide.boxSelectHintBoard',
    },
    modes: ['mouse', 'laptop', 'board'],
  },
  {
    id: 'pan',
    labelKey: 'canvas.gestureGuide.pan',
    hintKey: 'canvas.gestureGuide.panHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.panHintMouse',
      mobile: 'canvas.gestureGuide.panHintMobile',
      laptop: 'canvas.gestureGuide.panHintLaptop',
      board: 'canvas.gestureGuide.panHintBoard',
    },
    modes: ALL_MODES,
  },
  {
    id: 'pinch',
    labelKey: 'canvas.gestureGuide.pinch',
    hintKey: 'canvas.gestureGuide.pinchHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.pinchHintMouse',
      laptop: 'canvas.gestureGuide.pinchHintLaptop',
      board: 'canvas.gestureGuide.pinchHint',
    },
    modes: ALL_MODES,
  },
  {
    id: 'editNode',
    labelKey: 'canvas.gestureGuide.editNode',
    hintKey: 'canvas.gestureGuide.editNodeHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.editNodeHintMouse',
      laptop: 'canvas.gestureGuide.editNodeHintLaptop',
    },
    modes: ALL_MODES,
  },
  {
    id: 'fitView',
    labelKey: 'canvas.gestureGuide.fitView',
    hintKey: 'canvas.gestureGuide.fitViewHint',
    hintKeyByMode: {
      laptop: 'canvas.gestureGuide.fitViewHintLaptop',
    },
    modes: TOUCH_FIT_MODES,
  },
  {
    id: 'contextMenu',
    labelKey: 'canvas.gestureGuide.contextMenu',
    hintKey: 'canvas.gestureGuide.contextMenuHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.contextMenuHintMouse',
      laptop: 'canvas.gestureGuide.contextMenuHintLaptop',
    },
    modes: ALL_MODES,
  },
  {
    id: 'slashDelete',
    labelKey: 'canvas.gestureGuide.slashDelete',
    hintKey: 'canvas.gestureGuide.slashDeleteBoardHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.slashDeleteMouseHint',
    },
    modes: SLASH_MODES,
  },
  {
    id: 'slashSibling',
    labelKey: 'canvas.gestureGuide.slashSibling',
    hintKey: 'canvas.gestureGuide.slashSiblingBoardHint',
    hintKeyByMode: {
      mouse: 'canvas.gestureGuide.slashSiblingMouseHint',
    },
    modes: SLASH_MODES,
  },
  {
    id: 'resetZoom',
    labelKey: 'canvas.gestureGuide.resetZoom',
    hintKey: 'canvas.gestureGuide.resetZoomHint',
    modes: BOARD_ONLY,
  },
  {
    id: 'slideSwipe',
    labelKey: 'canvas.gestureGuide.slideSwipe',
    hintKey: 'canvas.gestureGuide.slideSwipeHint',
    modes: BOARD_ONLY,
  },
]

export function gestureGuideHint(row: MindMapGestureGuideRow, mode: CanvasInputMode): string {
  return row.hintKeyByMode?.[mode] ?? row.hintKey
}

export function gestureGuideRowsForMode(mode: CanvasInputMode): MindMapGestureGuideRow[] {
  return MIND_MAP_GESTURE_GUIDE_ROWS.filter((row) => row.modes.includes(mode))
}

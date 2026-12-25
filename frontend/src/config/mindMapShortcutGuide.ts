import { diagramInsertActions } from '@/canvas-ribbon/diagramInsertActions'
import { isMindMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import type { CanvasInputMode } from '@/config/canvasInputMode'

/** Mind-map v2 shortcut guide rows (display-only reference panel). */

export type MindMapShortcutGuideRow =
  | {
      id: string
      labelKey: string
      kind: 'keys'
      keys: string[]
    }
  | {
      id: string
      labelKey: string
      kind: 'edit'
    }
  | {
      id: string
      labelKey: string
      kind: 'arrows'
    }
  | {
      id: string
      labelKey: string
      kind: 'hint'
      hintKey: string
      icon: 'mouse' | 'hand'
    }

export const MIND_MAP_SHORTCUT_GUIDE_ROWS: MindMapShortcutGuideRow[] = [
  { id: 'tab', labelKey: 'canvas.shortcutGuide.addChild', kind: 'keys', keys: ['Tab', 'Insert'] },
  { id: 'enter', labelKey: 'canvas.shortcutGuide.addSibling', kind: 'keys', keys: ['Enter'] },
  { id: 'edit', labelKey: 'canvas.shortcutGuide.editText', kind: 'edit' },
  {
    id: 'editSecondary',
    labelKey: 'canvas.shortcutGuide.editSecondary',
    kind: 'hint',
    hintKey: 'canvas.shortcutGuide.editSecondaryHint',
    icon: 'mouse',
  },
  {
    id: 'delete',
    labelKey: 'canvas.shortcutGuide.deleteNode',
    kind: 'keys',
    keys: ['Delete', 'Backspace'],
  },
  { id: 'copy', labelKey: 'diagram.contextMenu.copy', kind: 'keys', keys: ['Ctrl+C'] },
  { id: 'cut', labelKey: 'diagram.contextMenu.cut', kind: 'keys', keys: ['Ctrl+X'] },
  { id: 'paste', labelKey: 'diagram.contextMenu.paste', kind: 'keys', keys: ['Ctrl+V'] },
  { id: 'arrows', labelKey: 'canvas.shortcutGuide.selectNav', kind: 'arrows' },
  { id: 'undo', labelKey: 'canvas.shortcutGuide.undo', kind: 'keys', keys: ['Ctrl+Z'] },
  {
    id: 'redo',
    labelKey: 'canvas.shortcutGuide.redo',
    kind: 'keys',
    keys: ['Ctrl+Shift+Z', 'Ctrl+Y'],
  },
  { id: 'save', labelKey: 'canvas.shortcutGuide.save', kind: 'keys', keys: ['Ctrl+S'] },
  {
    id: 'recalcLayout',
    labelKey: 'canvas.shortcutGuide.recalcLayout',
    kind: 'keys',
    keys: ['Ctrl+Shift+L'],
  },
  {
    id: 'learningSheetAnswers',
    labelKey: 'canvas.shortcutGuide.learningSheetAnswers',
    kind: 'keys',
    keys: ['Ctrl+Shift+H'],
  },
  { id: 'clearText', labelKey: 'canvas.shortcutGuide.clearText', kind: 'keys', keys: ['-'] },
  { id: 'cancel', labelKey: 'canvas.shortcutGuide.cancel', kind: 'keys', keys: ['Esc'] },
  {
    id: 'multiSelect',
    labelKey: 'canvas.shortcutGuide.multiSelect',
    kind: 'hint',
    hintKey: 'canvas.shortcutGuide.multiSelectHint',
    icon: 'mouse',
  },
  {
    id: 'canvasPan',
    labelKey: 'canvas.shortcutGuide.canvasPan',
    kind: 'hint',
    hintKey: 'canvas.shortcutGuide.canvasPanHint',
    icon: 'hand',
  },
]

/** Row ids that must have matching keyboard or clipboard handlers on the canvas editor. */
export const MIND_MAP_SHORTCUT_GUIDE_WIRED_ROW_IDS = [
  'tab',
  'enter',
  'edit',
  'delete',
  'copy',
  'cut',
  'paste',
  'arrows',
  'undo',
  'redo',
  'save',
  'recalcLayout',
  'clearText',
  'learningSheetAnswers',
  'cancel',
] as const

const LEARNING_SHEET_SHORTCUT_ROW_ID = 'learningSheetAnswers'
const EDIT_SECONDARY_SHORTCUT_ROW_ID = 'editSecondary'

/**
 * Box-select and pan hints follow the canvas input mode.
 * Mouse slash needs Ctrl so a plain drag can still cut.
 * Phone pan is one finger. Laptop pans with a two-finger pad swipe.
 * Tablet / board pans with two fingers. A finger drag on empty canvas box-selects.
 */
export function shortcutGuideHintKey(
  row: Extract<MindMapShortcutGuideRow, { kind: 'hint' }>,
  mode: CanvasInputMode
): string {
  if (row.id === 'multiSelect') {
    if (mode === 'mouse') return 'canvas.shortcutGuide.multiSelectHint'
    if (mode === 'board') return 'canvas.gestureGuide.boxSelectHintBoard'
    return 'canvas.shortcutGuide.multiSelectHintLaptop'
  }
  if (row.id === 'canvasPan') {
    if (mode === 'mouse') return 'canvas.gestureGuide.panHintMouse'
    if (mode === 'mobile') return 'canvas.gestureGuide.panHintMobile'
    if (mode === 'laptop') return 'canvas.gestureGuide.panHintLaptop'
    return 'canvas.gestureGuide.panHintBoard'
  }
  return row.hintKey
}

/** The second-line gesture is only listed while a diagram can show that line. */
export function shortcutGuideRowsForBilingual(
  rows: MindMapShortcutGuideRow[],
  bilingual: boolean
): MindMapShortcutGuideRow[] {
  if (bilingual) return rows
  return rows.filter((row) => row.id !== EDIT_SECONDARY_SHORTCUT_ROW_ID)
}

/** Phone pan owns the one-finger drag, so box select stays off there. */
export function shortcutGuideRowsForMode(
  rows: MindMapShortcutGuideRow[],
  mode: CanvasInputMode
): MindMapShortcutGuideRow[] {
  if (mode !== 'mobile') return rows
  return rows.filter((row) => row.id !== 'multiSelect')
}

const MIND_MAP_ONLY_SHORTCUT_ROW_IDS = new Set(['tab', 'enter', 'arrows'])

function pinLearningSheetShortcutRow(
  rows: MindMapShortcutGuideRow[],
  isLearningSheet: boolean
): MindMapShortcutGuideRow[] {
  const learningRow = rows.find((row) => row.id === LEARNING_SHEET_SHORTCUT_ROW_ID)
  const otherRows = rows.filter((row) => row.id !== LEARNING_SHEET_SHORTCUT_ROW_ID)
  if (!isLearningSheet || !learningRow) return rows
  return [learningRow, ...otherRows]
}

function keysRow(id: string, labelKey: string, keys: string[]): MindMapShortcutGuideRow {
  return { id, labelKey, kind: 'keys', keys }
}

/** Enter adds the first toolbar level. Tab adds the second level when that map has one. */
function thinkingMapInsertRows(diagramType: string | null | undefined): MindMapShortcutGuideRow[] {
  return diagramInsertActions(diagramType).flatMap((action) => {
    const keys = action.shortcutKeys
    if (!keys || keys.length === 0) return []
    const id = keys[0] === 'Tab' ? 'tab' : 'enter'
    return [keysRow(id, action.labelKey, [...keys])]
  })
}

/** Pin learning-sheet shortcut at top while mode is active (visible without scrolling). */
export function resolveMindMapShortcutGuideRows(
  isLearningSheet: boolean
): MindMapShortcutGuideRow[] {
  return pinLearningSheetShortcutRow(MIND_MAP_SHORTCUT_GUIDE_ROWS, isLearningSheet)
}

/**
 * Shortcut card for the open diagram.
 * Mind maps keep child / sibling / arrow navigation.
 * Thinking maps list Enter for the first add. Maps with a second level also list Tab.
 */
export function resolveDiagramShortcutGuideRows(
  diagramType: string | null | undefined,
  isLearningSheet: boolean
): MindMapShortcutGuideRow[] {
  if (isMindMapDiagramType(diagramType)) {
    return resolveMindMapShortcutGuideRows(isLearningSheet)
  }
  const shared = MIND_MAP_SHORTCUT_GUIDE_ROWS.filter(
    (row) => !MIND_MAP_ONLY_SHORTCUT_ROW_IDS.has(row.id)
  )
  const inserts = thinkingMapInsertRows(diagramType)
  return pinLearningSheetShortcutRow([...inserts, ...shared], isLearningSheet)
}

import { describe, expect, it } from 'vitest'

import {
  resolveEnterKeyEvent,
  resolveInsertKeyEvent,
  resolveTabKeyEvent,
} from '@/composables/canvasPage/canvasPageEditorShortcutRouting'
import { collabHistoryWouldBlock } from '@/composables/canvasPage/useCanvasCollabHistoryGuard'
import {
  MIND_MAP_SHORTCUT_GUIDE_ROWS,
  MIND_MAP_SHORTCUT_GUIDE_WIRED_ROW_IDS,
  resolveDiagramShortcutGuideRows,
  resolveMindMapShortcutGuideRows,
  shortcutGuideHintKey,
  shortcutGuideRowsForBilingual,
  shortcutGuideRowsForMode,
} from '@/config/mindMapShortcutGuide'

describe('canvasPageEditorShortcutRouting', () => {
  describe('resolveTabKeyEvent', () => {
    it('routes mind map Tab to add child', () => {
      expect(resolveTabKeyEvent('mindmap')).toBe('diagram:add_child_requested')
      expect(resolveTabKeyEvent('mind_map')).toBe('diagram:add_child_requested')
    })

    it('routes flow, tree, brace, double bubble, and cause-effect Tab to the second level', () => {
      expect(resolveTabKeyEvent('flow_map')).toBe('diagram:add_child_requested')
      expect(resolveTabKeyEvent('tree_map')).toBe('diagram:add_child_requested')
      expect(resolveTabKeyEvent('brace_map')).toBe('diagram:add_child_requested')
      expect(resolveTabKeyEvent('double_bubble_map')).toBe('diagram:add_child_requested')
      expect(resolveTabKeyEvent('multi_flow_map')).toBe('diagram:add_child_requested')
    })

    it('does not add a node when Tab is pressed on a single-level thinking map', () => {
      expect(resolveTabKeyEvent('bubble_map')).toBeNull()
      expect(resolveTabKeyEvent('circle_map')).toBeNull()
      expect(resolveTabKeyEvent('bridge_map')).toBeNull()
    })

    it('routes the generic diagram type Tab to add node', () => {
      expect(resolveTabKeyEvent('diagram')).toBe('diagram:add_node_requested')
    })

    it('returns null for concept map', () => {
      expect(resolveTabKeyEvent('concept_map')).toBeNull()
    })
  })

  describe('resolveInsertKeyEvent', () => {
    it('routes mind map Insert to add child (Tab alias)', () => {
      expect(resolveInsertKeyEvent('mindmap')).toBe('diagram:add_child_requested')
      expect(resolveInsertKeyEvent('mind_map')).toBe('diagram:add_child_requested')
    })

    it('ignores Insert on non-mind-map diagram types', () => {
      expect(resolveInsertKeyEvent('brace_map')).toBeNull()
      expect(resolveInsertKeyEvent('flow_map')).toBeNull()
      expect(resolveInsertKeyEvent('bubble_map')).toBeNull()
      expect(resolveInsertKeyEvent('concept_map')).toBeNull()
      expect(resolveInsertKeyEvent(null)).toBeNull()
    })
  })

  describe('resolveEnterKeyEvent', () => {
    it('routes mind map Enter to add sibling', () => {
      expect(resolveEnterKeyEvent('mindmap')).toBe('diagram:add_sibling_requested')
      expect(resolveEnterKeyEvent('mind_map')).toBe('diagram:add_sibling_requested')
    })

    it('routes tree and multi-flow maps Enter to add node', () => {
      expect(resolveEnterKeyEvent('tree_map')).toBe('diagram:add_node_requested')
      expect(resolveEnterKeyEvent('multi_flow_map')).toBe('diagram:add_node_requested')
    })

    it('routes brace and flow maps Enter to add node', () => {
      expect(resolveEnterKeyEvent('brace_map')).toBe('diagram:add_node_requested')
      expect(resolveEnterKeyEvent('flow_map')).toBe('diagram:add_node_requested')
    })

    it('returns null for concept map only', () => {
      expect(resolveEnterKeyEvent('concept_map')).toBeNull()
    })

    it('routes bubble and circle maps Enter to add node', () => {
      expect(resolveEnterKeyEvent('bubble_map')).toBe('diagram:add_node_requested')
      expect(resolveEnterKeyEvent('circle_map')).toBe('diagram:add_node_requested')
      expect(resolveEnterKeyEvent('bridge_map')).toBe('diagram:add_node_requested')
    })
  })
})

describe('mindMapShortcutGuide parity', () => {
  it('lists every wired keyboard row in the guide config', () => {
    const rowIds = MIND_MAP_SHORTCUT_GUIDE_ROWS.map((row) => row.id)
    for (const wiredId of MIND_MAP_SHORTCUT_GUIDE_WIRED_ROW_IDS) {
      expect(rowIds).toContain(wiredId)
    }
  })

  it('documents mind-map Tab/Insert and Enter shortcuts', () => {
    const tabRow = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'tab')
    const enterRow = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'enter')
    expect(tabRow?.kind).toBe('keys')
    expect(enterRow?.kind).toBe('keys')
    if (tabRow?.kind === 'keys') {
      expect(tabRow.keys).toEqual(['Tab', 'Insert'])
    }
    if (enterRow?.kind === 'keys') {
      expect(enterRow.keys).toEqual(['Enter'])
    }
  })

  it('documents redo, save, clear text, and escape shortcuts', () => {
    const redo = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'redo')
    const save = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'save')
    const recalcLayout = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'recalcLayout')
    const clearText = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'clearText')
    const cancel = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'cancel')

    expect(redo?.kind).toBe('keys')
    expect(save?.kind).toBe('keys')
    expect(recalcLayout?.kind).toBe('keys')
    expect(clearText?.kind).toBe('keys')
    expect(cancel?.kind).toBe('keys')

    if (redo?.kind === 'keys') {
      expect(redo.keys).toContain('Ctrl+Shift+Z')
    }
    if (save?.kind === 'keys') {
      expect(save.keys).toEqual(['Ctrl+S'])
    }
    if (recalcLayout?.kind === 'keys') {
      expect(recalcLayout.keys).toEqual(['Ctrl+Shift+L'])
    }
    if (clearText?.kind === 'keys') {
      expect(clearText.keys).toEqual(['-'])
    }
    const learningSheetAnswers = MIND_MAP_SHORTCUT_GUIDE_ROWS.find(
      (row) => row.id === 'learningSheetAnswers'
    )
    expect(learningSheetAnswers?.kind).toBe('keys')
    if (learningSheetAnswers?.kind === 'keys') {
      expect(learningSheetAnswers.keys).toEqual(['Ctrl+Shift+H'])
    }
    if (cancel?.kind === 'keys') {
      expect(cancel.keys).toEqual(['Esc'])
    }
  })

  it('lists Enter and hides Tab on a single-level thinking map', () => {
    const rows = resolveDiagramShortcutGuideRows('circle_map', false)
    expect(rows.some((row) => row.id === 'tab')).toBe(false)
    expect(rows[0]?.id).toBe('enter')
    expect(rows[0]?.kind === 'keys' && rows[0].labelKey).toBe('canvas.toolbar.addNode')
    const bridge = resolveDiagramShortcutGuideRows('bridge_map', false)
    expect(bridge[0]?.id).toBe('enter')
    expect(bridge[0]?.kind === 'keys' && bridge[0].labelKey).toBe('canvas.toolbar.addAnalogyPair')
    expect(bridge.some((row) => row.id === 'tab')).toBe(false)
  })

  it('lists Enter for the first level and Tab for the second', () => {
    const expected: Record<string, [string, string]> = {
      flow_map: ['canvas.toolbar.addStep', 'canvas.toolbar.addSubstep'],
      tree_map: ['canvas.toolbar.addBranch', 'canvas.toolbar.addTreeItem'],
      brace_map: ['canvas.toolbar.addPart', 'canvas.toolbar.addSubpart'],
      double_bubble_map: ['canvas.toolbar.addSimilarity', 'canvas.toolbar.addDifference'],
      multi_flow_map: ['canvas.toolbar.addCause', 'canvas.toolbar.addEffect'],
    }
    for (const [diagramType, [enterLabel, tabLabel]] of Object.entries(expected)) {
      const rows = resolveDiagramShortcutGuideRows(diagramType, false)
      expect(rows[0]?.id).toBe('enter')
      expect(rows[1]?.id).toBe('tab')
      if (rows[0]?.kind === 'keys') {
        expect(rows[0].keys).toEqual(['Enter'])
        expect(rows[0].labelKey).toBe(enterLabel)
      }
      if (rows[1]?.kind === 'keys') {
        expect(rows[1].keys).toEqual(['Tab'])
        expect(rows[1].labelKey).toBe(tabLabel)
      }
    }
  })

  it('lists Ctrl+double-click for the second line only while a diagram is bilingual', () => {
    const row = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((item) => item.id === 'editSecondary')
    expect(row?.kind).toBe('hint')
    if (row?.kind === 'hint') {
      expect(row.labelKey).toBe('canvas.shortcutGuide.editSecondary')
      expect(row.hintKey).toBe('canvas.shortcutGuide.editSecondaryHint')
    }
    const visible = shortcutGuideRowsForBilingual(MIND_MAP_SHORTCUT_GUIDE_ROWS, true)
    const hidden = shortcutGuideRowsForBilingual(MIND_MAP_SHORTCUT_GUIDE_ROWS, false)
    expect(visible.some((item) => item.id === 'editSecondary')).toBe(true)
    expect(hidden.some((item) => item.id === 'editSecondary')).toBe(false)
  })

  it('pins learning sheet answers shortcut at top while learning sheet mode is active', () => {
    const pinned = resolveMindMapShortcutGuideRows(true)
    expect(pinned[0]?.id).toBe('learningSheetAnswers')

    const normal = resolveMindMapShortcutGuideRows(false)
    expect(normal.map((row) => row.id)).toEqual(MIND_MAP_SHORTCUT_GUIDE_ROWS.map((row) => row.id))
  })

  it('uses Ctrl box-select only where slash owns the plain drag', () => {
    const multi = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'multiSelect')
    const pan = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'canvasPan')
    if (multi?.kind !== 'hint' || pan?.kind !== 'hint') throw new Error('missing hint rows')
    expect(shortcutGuideHintKey(multi, 'mouse')).toBe('canvas.shortcutGuide.multiSelectHint')
    expect(shortcutGuideHintKey(multi, 'board')).toBe('canvas.gestureGuide.boxSelectHintBoard')
    expect(shortcutGuideHintKey(multi, 'laptop')).toBe('canvas.shortcutGuide.multiSelectHintLaptop')
    expect(
      shortcutGuideRowsForMode(MIND_MAP_SHORTCUT_GUIDE_ROWS, 'mobile').some(
        (row) => row.id === 'multiSelect'
      )
    ).toBe(false)
    expect(
      shortcutGuideRowsForMode(MIND_MAP_SHORTCUT_GUIDE_ROWS, 'laptop').some(
        (row) => row.id === 'multiSelect'
      )
    ).toBe(true)
    expect(shortcutGuideHintKey(pan, 'mouse')).toBe('canvas.gestureGuide.panHintMouse')
    expect(shortcutGuideHintKey(pan, 'mobile')).toBe('canvas.gestureGuide.panHintMobile')
    expect(shortcutGuideHintKey(pan, 'laptop')).toBe('canvas.gestureGuide.panHintLaptop')
    expect(shortcutGuideHintKey(pan, 'board')).toBe('canvas.gestureGuide.panHintBoard')
    const copy = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'copy')
    const cut = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'cut')
    const paste = MIND_MAP_SHORTCUT_GUIDE_ROWS.find((row) => row.id === 'paste')
    expect(copy?.kind).toBe('keys')
    expect(cut?.kind).toBe('keys')
    expect(paste?.kind).toBe('keys')
    if (copy?.kind === 'keys') expect(copy.keys).toEqual(['Ctrl+C'])
    if (cut?.kind === 'keys') expect(cut.keys).toEqual(['Ctrl+X'])
    if (paste?.kind === 'keys') expect(paste.keys).toEqual(['Ctrl+V'])
  })
})

describe('collabHistoryWouldBlock', () => {
  const baseData = {
    nodes: [
      { id: 'a', text: 'A' },
      { id: 'b', text: 'B' },
    ],
  }
  const prevData = {
    nodes: [
      { id: 'a', text: 'A-old' },
      { id: 'b', text: 'B' },
    ],
  }

  it('returns false when not in a workshop', () => {
    expect(
      collabHistoryWouldBlock('undo', {
        workshopCode: null,
        activeEditors: new Map([['a', { user_id: 99 }]]),
        currentUserId: 1,
        history: [{ data: prevData }],
        historyIndex: 1,
        data: baseData,
      })
    ).toBe(false)
  })

  it('blocks undo when another user is editing a changed node', () => {
    expect(
      collabHistoryWouldBlock('undo', {
        workshopCode: 'WS1',
        activeEditors: new Map([['a', { user_id: 99 }]]),
        currentUserId: 1,
        history: [{ data: prevData }],
        historyIndex: 1,
        data: baseData,
      })
    ).toBe(true)
  })

  it('allows undo when the current user holds the active editor lock', () => {
    expect(
      collabHistoryWouldBlock('undo', {
        workshopCode: 'WS1',
        activeEditors: new Map([['a', { user_id: 1 }]]),
        currentUserId: 1,
        history: [{ data: prevData }],
        historyIndex: 1,
        data: baseData,
      })
    ).toBe(false)
  })
})

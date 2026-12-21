import { describe, expect, it } from 'vitest'

import type { CanvasInputMode } from '@/config/canvasInputMode'
import { gestureGuideHint, gestureGuideRowsForMode } from '@/config/mindMapGestureGuide'

const SLASH = ['slashDelete', 'slashSibling']
const BOARD_SHORTCUTS = ['resetZoom', 'slideSwipe']
const RETIRED_SHORTCUTS = ['undoRedo', 'tools']

describe('mindMapGestureGuide', () => {
  it('lists one column per segment and hides board shortcuts elsewhere', () => {
    const modes: CanvasInputMode[] = ['mouse', 'laptop', 'mobile', 'board']
    for (const mode of modes) {
      const rows = gestureGuideRowsForMode(mode)
      const ids = rows.map((row) => row.id)
      expect(ids).toContain('dragDrop')
      expect(ids).toContain('pan')
      expect(ids.includes('boxSelect')).toBe(mode !== 'mobile')
      expect(ids.includes('fitView')).toBe(mode !== 'mouse')
      expect(ids).not.toContain('rotate')
      expect(ids).not.toContain('slashChild')
      for (const row of rows) {
        expect(gestureGuideHint(row, mode).startsWith('canvas.gestureGuide.')).toBe(true)
      }
      if (mode === 'mouse' || mode === 'board') {
        for (const id of SLASH) expect(ids).toContain(id)
      } else {
        for (const id of SLASH) expect(ids).not.toContain(id)
      }
      if (mode === 'board') {
        for (const id of BOARD_SHORTCUTS) expect(ids).toContain(id)
      } else {
        for (const id of BOARD_SHORTCUTS) expect(ids).not.toContain(id)
      }
      for (const id of RETIRED_SHORTCUTS) expect(ids).not.toContain(id)
    }
  })

  it('says one-finger pan on mobile, pad swipe on laptop, and two-finger drag on the board', () => {
    const pan = (mode: CanvasInputMode) => {
      const row = gestureGuideRowsForMode(mode).find((item) => item.id === 'pan')
      if (!row) throw new Error('missing pan row')
      return gestureGuideHint(row, mode)
    }
    expect(pan('mouse')).toBe('canvas.gestureGuide.panHintMouse')
    expect(pan('mobile')).toBe('canvas.gestureGuide.panHintMobile')
    expect(pan('laptop')).toBe('canvas.gestureGuide.panHintLaptop')
    expect(pan('board')).toBe('canvas.gestureGuide.panHintBoard')
  })

  it('matches clicks, long-press drags, and wheel zoom to the mode that does them', () => {
    const hint = (mode: CanvasInputMode, id: string) => {
      const row = gestureGuideRowsForMode(mode).find((item) => item.id === id)
      if (!row) throw new Error(`missing ${id} for ${mode}`)
      return gestureGuideHint(row, mode)
    }
    expect(hint('mouse', 'tap')).toBe('canvas.gestureGuide.tapHintMouse')
    expect(hint('laptop', 'tap')).toBe('canvas.gestureGuide.tapHintLaptop')
    expect(hint('board', 'tap')).toBe('canvas.gestureGuide.tapHint')
    expect(hint('mouse', 'editNode')).toBe('canvas.gestureGuide.editNodeHintMouse')
    expect(hint('laptop', 'editNode')).toBe('canvas.gestureGuide.editNodeHintLaptop')
    expect(hint('board', 'editNode')).toBe('canvas.gestureGuide.editNodeHint')
    expect(hint('mouse', 'contextMenu')).toBe('canvas.gestureGuide.contextMenuHintMouse')
    expect(hint('laptop', 'contextMenu')).toBe('canvas.gestureGuide.contextMenuHintLaptop')
    expect(hint('laptop', 'fitView')).toBe('canvas.gestureGuide.fitViewHintLaptop')
    expect(hint('mobile', 'contextMenu')).toBe('canvas.gestureGuide.contextMenuHint')
    expect(hint('board', 'contextMenu')).toBe('canvas.gestureGuide.contextMenuHint')
    expect(hint('mouse', 'pinch')).toBe('canvas.gestureGuide.pinchHintMouse')
    expect(hint('laptop', 'pinch')).toBe('canvas.gestureGuide.pinchHintLaptop')
    expect(hint('board', 'pinch')).toBe('canvas.gestureGuide.pinchHint')
    expect(hint('mobile', 'pinch')).toBe('canvas.gestureGuide.pinchHint')
    expect(hint('mouse', 'dragDrop')).toBe('canvas.gestureGuide.dragDropHintLaptop')
    expect(hint('laptop', 'dragDrop')).toBe('canvas.gestureGuide.dragDropHintLaptop')
    expect(hint('board', 'dragDrop')).toBe('canvas.gestureGuide.dragDropHintTouch')
    expect(hint('mobile', 'dragDrop')).toBe('canvas.gestureGuide.dragDropHintTouch')
    expect(hint('mouse', 'boxSelect')).toBe('canvas.gestureGuide.boxSelectHintCtrl')
    expect(hint('laptop', 'boxSelect')).toBe('canvas.gestureGuide.boxSelectHint')
    expect(hint('board', 'boxSelect')).toBe('canvas.gestureGuide.boxSelectHintBoard')
  })
})

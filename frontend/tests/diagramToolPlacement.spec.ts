import { describe, expect, it } from 'vitest'

import { diagramToolStyle } from '@/config/diagramToolPlacement'

describe('diagram tool placement', () => {
  it('puts a horizontal diagram under the row', () => {
    const style = diagramToolStyle('double_bubble_map', { x: 40, y: 30, w: 50, h: 40 })
    expect(style.top).toBe('50.8%')
    expect(style.right).toBe('35%')
  })

  it('puts a brace map above its footer', () => {
    const style = diagramToolStyle('brace_map', { x: 50, y: 55, w: 70, h: 60 })
    expect(style.bottom).toBe('75.8%')
  })

  it('moves off a side that has no slide margin', () => {
    const style = diagramToolStyle('flow_map', { x: 50, y: 80, w: 40, h: 36 })
    expect(style.bottom).toBe('38.8%')
    expect(style.top).toBe('auto')
  })

  it('keeps mind-map buttons on the root side', () => {
    const style = diagramToolStyle('mindmap', { x: 50, y: 50, w: 40, h: 40 })
    expect(style.right).toBe('70.8%')
  })
})

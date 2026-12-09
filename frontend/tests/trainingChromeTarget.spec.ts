import { describe, expect, it } from 'vitest'

import {
  chromeControlId,
  chromeElement,
  resolveTrainingAnimTarget,
} from '@/composables/training/trainingChromeTarget'
import { nodeAnimKey } from '@/config/trainingElementAnims'

function mount(html: string): HTMLElement {
  const root = document.createElement('div')
  root.innerHTML = html
  document.body.append(root)
  return root
}

describe('training chrome animation targets', () => {
  it('names a tab from its test id and a toolbar button from its label', () => {
    const root = mount(`
      <div class="mm-ribbon-tabs">
        <button type="button" data-testid="mindmap-ribbon-tab-file">文件</button>
      </div>
      <div class="mm-toolbar">
        <button type="button" title="撤销">撤销</button>
        <button type="button" title="重做">重做</button>
      </div>
      <div class="mm-status">
        <button type="button" data-testid="mindmap-ribbon-zoom-in" aria-label="放大"></button>
      </div>
      <div class="vue-flow__node" data-id="n1">比较</div>
    `)
    const tab = root.querySelector('[data-testid="mindmap-ribbon-tab-file"]')
    const undo = root.querySelector('.mm-toolbar button')
    const zoom = root.querySelector('[data-testid="mindmap-ribbon-zoom-in"]')
    const node = root.querySelector('.vue-flow__node')
    if (!tab || !undo || !zoom || !node) throw new Error('controls missing')
    expect(chromeControlId(tab as HTMLElement)).toBe('chrome:mindmap-ribbon-tab-file')
    expect(resolveTrainingAnimTarget(undo, root)).toMatchObject({
      id: 'chrome:toolbar:撤销',
      label: '撤销',
      kind: 'chrome',
    })
    expect(resolveTrainingAnimTarget(zoom, root)?.id).toBe('chrome:mindmap-ribbon-zoom-in')
    expect(resolveTrainingAnimTarget(node, root)).toEqual({
      id: nodeAnimKey('n1'),
      label: '比较',
      kind: 'node',
    })
    expect(chromeElement(root, 'chrome:mindmap-ribbon-zoom-in')).toBe(zoom)
    expect(chromeElement(root, 'chrome:toolbar:撤销')).toBe(undo)
    root.remove()
  })
})

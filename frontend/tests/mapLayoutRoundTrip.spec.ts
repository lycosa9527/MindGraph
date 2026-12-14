import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDiagramStore } from '@/stores/diagram'
import { loadSpecForDiagramType } from '@/stores/specLoader'
import { must } from '@/utils/must'

describe('layout across import, edit and save', () => {
  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it.each([
    ['flow_map', 'flow-topic', 'flow-step-0', 'flow'],
    ['bubble_map', 'topic', 'bubble-0', 'bubble'],
  ] as const)(
    'keeps %s pictures and repairs id-less legacy edges',
    (type, source, target, role) => {
      const store = useDiagramStore()
      store.loadFromSpec(
        {
          nodes: [
            { id: source, type: 'topic', text: 'Topic', position: { x: 0, y: 0 } },
            { id: target, type: role, text: 'Item', position: { x: 200, y: 0 } },
          ],
          connections: [{ source, target }],
          _mindmap_adornments: { [target]: { imageUrl: '/item.jpg' } },
        },
        type
      )
      const id = must(store.data?.nodes.find((node) => node.text === 'Item')).id
      expect(id).not.toBe(target)
      expect(store.data?.connections[0]).toMatchObject({
        id: expect.any(String),
        source,
        target: id,
      })
      expect(store.getSpecForSave()?._mindmap_adornments).toEqual({
        [id]: { imageUrl: '/item.jpg' },
      })
    }
  )

  it.each([true, false])('retains vertical flow through rebuild (topic stamp: %s)', (stamped) => {
    const store = useDiagramStore()
    const { nodes, connections } = loadSpecForDiagramType(
      { title: 'T', steps: ['A', 'B'], orientation: 'vertical' },
      'flow_map'
    )
    if (!stamped) nodes[0].data = {}
    store.loadFromSpec({ nodes, connections }, 'flow_map')
    expect(store.data?.nodes[0].data?.orientation).toBe('vertical')
    expect(store.getSpecForSave()?.orientation).toBe('vertical')
    expect(store.buildFlowMapSpecFromNodes()?.orientation).toBe('vertical')
  })

  it('retains brace alternatives across save and reopen', () => {
    const store = useDiagramStore()
    const alternatives = ['Material', 'Function']
    store.loadFromSpec(
      {
        whole: 'Car',
        parts: [{ name: 'Wheel' }],
        dimension: 'Parts',
        alternative_dimensions: alternatives,
      },
      'brace_map'
    )
    store.loadFromSpec(must(store.getSpecForSave()), 'brace_map')
    expect(store.getSpecForSave()?.alternative_dimensions).toEqual(alternatives)
  })

  it.each(['move', 'paste', 'swap', 'reorder'])(
    'uses visible flow slots for %s after importing sparse indices',
    (action) => {
      const store = useDiagramStore()
      const { nodes, connections } = loadSpecForDiagramType(
        {
          title: 'Trip',
          steps: ['A', 'B', 'C'],
          substeps: [{ step: 'A', substeps: ['Start'] }],
          secondary: { steps: ['甲', '乙', '丙'], substeps: [{ substeps: ['开始'] }] },
        },
        'flow_map'
      )
      for (const { data } of nodes) {
        if (data && typeof data.stepIndex === 'number') data.stepIndex += 4
        if (data && typeof data.substepIndex === 'number') data.substepIndex += 2
      }
      store.loadFromSpec({ nodes, connections }, 'flow_map')
      const node = (text: string) => must(store.data?.nodes.find((item) => item.text === text))
      const target = node('C').id
      if (action === 'paste') {
        expect(store.copySelectedNodes([node('Start').id])).toBe(true)
        expect(store.pasteClipboardAt({ anchorNodeId: target })).toBe(true)
      } else if (action === 'move') {
        expect(store.moveNodeBySwap(node('Start').id, target)).toBe(true)
      } else {
        expect(
          store.moveNodeBySwap(node('A').id, target, action === 'swap' ? undefined : 'after')
        ).toBe(true)
        expect(store.buildFlowMapSpecFromNodes()?.secondary).toMatchObject({
          steps: action === 'swap' ? ['丙', '乙', '甲'] : ['乙', '丙', '甲'],
        })
      }
      const parentId = action === 'move' || action === 'paste' ? target : node('A').id
      expect(
        store.data?.nodes.find((child) => child.data?.parentStepId === parentId)
      ).toMatchObject({
        text: 'Start',
        textSecondary: '开始',
      })
      expect(node('C').textSecondary).toBe('丙')
    }
  )

  it('cuts both bridge words from the keyboard and pastes them as one pair', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        dimension: 'is to',
        analogies: [
          { left: 'A', right: 'a' },
          { left: 'B', right: 'b' },
        ],
      },
      'bridge_map'
    )
    store.selectNodes(must(store.data?.nodes.find((node) => node.text === 'A')).id)
    expect(store.cutSelectedNodes()).toBe(true)
    const words = () =>
      store.data?.nodes.filter((node) => node.type === 'branch').map((node) => node.text)
    expect(words()).toEqual(['B', 'b'])
    expect(store.pasteClipboardAt({})).toBe(true)
    expect(words()).toEqual(['B', 'b', 'A', 'a'])
  })

  it.each(['flow_map', 'double_bubble_map'] as const)(
    'blanks both languages on generated %s worksheets',
    (type) => {
      const store = useDiagramStore()
      const input =
        type === 'flow_map'
          ? { title: 'Process', steps: ['共同'], secondary: { steps: ['common'] } }
          : {
              left: 'A',
              right: 'B',
              similarities: ['共同'],
              secondary: { similarities: ['common'] },
            }
      store.loadFromSpec({ ...input, is_learning_sheet: true, hidden_node_percentage: 1 }, type)
      const hidden = must(store.data?.nodes.find((node) => node.data?.hidden))
      expect(hidden).toMatchObject({
        text: '',
        textSecondary: '',
        data: {
          hiddenAnswer: '共同',
          hiddenAnswerSecondary: 'common',
        },
      })
    }
  )

  it('repairs a saved blank whose translation was left in the display field', () => {
    const store = useDiagramStore()
    const { nodes, connections } = loadSpecForDiagramType(
      { title: 'Trip', steps: ['Start'] },
      'flow_map'
    )
    nodes[1] = {
      ...nodes[1],
      text: '',
      textSecondary: '开始',
      data: { ...nodes[1].data, hidden: true, hiddenAnswer: 'Start' },
    }
    store.loadFromSpec({ nodes, connections, is_learning_sheet: true }, 'flow_map')
    expect(store.data?.nodes[1]).toMatchObject({
      textSecondary: '',
      data: { hiddenAnswerSecondary: '开始' },
    })
    expect(store.buildFlowMapSpecFromNodes()?.secondary).toMatchObject({ steps: ['开始'] })
    store.toggleFlowMapOrientation()
    expect(store.data?.nodes[1]).toMatchObject({
      text: '',
      textSecondary: '',
      data: { hiddenAnswerSecondary: '开始' },
    })
  })

  it('does not multiply an empty capsule width on every rebuild', () => {
    const store = useDiagramStore()
    store.loadFromSpec({ left: 'A', right: 'B', similarities: [''] }, 'double_bubble_map')
    const capsule = () => must(store.data?.nodes.find((node) => node.text === ''))
    const original = must(capsule().style)
    for (let i = 0; i < 3; i++) {
      store.nodeDimensions[capsule().id] = {
        width: Number(original.width),
        height: Number(original.height),
      }
      store.loadFromSpec(must(store.getDoubleBubbleSpecFromData()), 'double_bubble_map')
      expect(capsule().style).toEqual(original)
    }
  })

  it('recomputes direct double-bubble edits without a mounted editor', () => {
    const store = useDiagramStore()
    store.loadFromSpec({ left: 'A', right: 'B', similarities: ['C'] }, 'double_bubble_map')
    const topic = () => must(store.data?.nodes.find((node) => node.id === 'left-topic'))
    const size = Number(topic().style?.size)
    store.updateNode(topic().id, { text: '主题'.repeat(6) })
    expect(Number(topic().style?.size)).toBeGreaterThan(size)
    store.updateNode(topic().id, { text: 'A' })
    expect(topic().style?.size).toBe(size)
  })
})

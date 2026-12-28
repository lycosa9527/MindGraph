import { describe, expect, it } from 'vitest'

import { draftFromSpec, retargetDraft, specFromDraft } from '@/utils/handdrawnImportManual'

describe('handdrawn import manual draft', () => {
  it('round-trips a double bubble, a flow, and a mind map', () => {
    const doubleSpec = {
      left: '2.4g',
      right: '5g',
      similarities: ['无线频段'],
      left_differences: ['频率较低'],
      right_differences: ['频率较高'],
    }
    const doubleDraft = draftFromSpec('double_bubble_map', doubleSpec)
    if (!doubleDraft) throw new Error('double bubble draft missing')
    expect(specFromDraft(doubleDraft)).toEqual(doubleSpec)

    const flowSpec = {
      title: '接收SSTV',
      steps: ['准备阶段'],
      substeps: [{ step: '准备阶段', stepIndex: 0, substeps: ['确认频率与模式'] }],
    }
    const flowDraft = draftFromSpec('flow_map', flowSpec)
    if (!flowDraft) throw new Error('flow draft missing')
    expect(specFromDraft(flowDraft)).toEqual(flowSpec)

    const mindDraft = draftFromSpec('mindmap', {
      topic: '露和霜',
      children: [{ text: '课程定位', children: [{ text: '学科：科学' }] }],
    })
    if (!mindDraft) throw new Error('mind map draft missing')
    expect(mindDraft.outline).toBe('课程定位\n  学科：科学')
    expect(specFromDraft(mindDraft)).toEqual({
      topic: '露和霜',
      children: [{ text: '课程定位', children: [{ text: '学科：科学' }] }],
    })

    const airplaneDraft = draftFromSpec('mindmap', {
      topic: '飞机为什么能飞',
      children: [
        { text: '升力机制', children: [{ text: '伯努利原理' }, { text: '牛顿第三定律' }] },
        { text: '机翼几何与参数', children: [{ text: '迎角' }] },
      ],
    })
    if (!airplaneDraft) throw new Error('airplane mind map draft missing')
    expect(airplaneDraft.topic).toBe('飞机为什么能飞')
    expect(airplaneDraft.outline).toBe(
      '升力机制\n  伯努利原理\n  牛顿第三定律\n机翼几何与参数\n  迎角'
    )
  })

  it('keeps the text when the confirmed type changes', () => {
    const draft = draftFromSpec('mindmap', {
      topic: '天气',
      children: [{ text: '露' }, { text: '霜' }],
    })
    if (!draft) throw new Error('draft missing')
    const asCircle = retargetDraft(draft, 'circle_map')
    expect(asCircle.diagramType).toBe('circle_map')
    expect(asCircle.topic).toBe('天气')
    expect(specFromDraft(asCircle)).toEqual({ topic: '天气', context: ['露', '霜'] })
  })

  it('reads a Novak persist concept map into the manual draft', () => {
    const draft = draftFromSpec('concept_map', {
      type: 'concept_map',
      focus_question: '水循环是怎样的？',
      topic: '焦点问题：水循环是怎样的？',
      nodes: [
        { id: 'focus-question', type: 'topic', text: '焦点问题：水循环是怎样的？' },
        { id: 'c0', type: 'branch', text: '蒸发' },
        { id: 'lp0', type: 'linking_phrase', text: '形成' },
        { id: 'c1', type: 'branch', text: '降水' },
      ],
      connections: [
        { id: 'e0', source: 'c0', target: 'lp0' },
        { id: 'e1', source: 'lp0', target: 'c1' },
      ],
    })
    if (!draft) throw new Error('concept map draft missing')
    expect(draft.topic).toBe('水循环是怎样的？')
    expect(draft.items).toBe('蒸发\n降水')
    expect(draft.relationships).toBe('蒸发 | 形成 | 降水')
  })

  it('confirms a concept-map draft as a Novak persist spec', () => {
    const draft = draftFromSpec('concept_map', {
      topic: '水循环',
      concepts: ['蒸发', '降水'],
      relationships: [{ from: '蒸发', to: '降水', label: '形成' }],
    })
    if (!draft) throw new Error('concept map draft missing')
    const spec = specFromDraft(draft)
    if (!spec) throw new Error('concept map persist missing')
    expect(spec.type).toBe('concept_map')
    expect(Array.isArray(spec.nodes)).toBe(true)
    expect(Array.isArray(spec.connections)).toBe(true)
    const nodes = spec.nodes as Array<{ type?: string; text?: string }>
    expect(nodes.some((node) => node.type === 'linking_phrase' && node.text === '形成')).toBe(true)
    expect(spec.concepts).toBeUndefined()
  })
})

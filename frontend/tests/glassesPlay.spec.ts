import { describe, expect, it } from 'vitest'

import {
  clockwiseFromTop,
  doubleBubbleRevealOrder,
  doubleBubbleWindowOrder,
  linesBetweenShown,
  treeMapRevealPlan,
} from '@/composables/training/glassesPlay'
import { mindGlassDemoSteps } from '@/composables/training/mindGlassDemo'

describe('glasses play', () => {
  it('orders bubbles clockwise from the top', () => {
    const center = { id: 'topic', x: 0, y: 0 }
    const order = clockwiseFromTop(
      [
        { id: 'east', x: 10, y: 0 },
        { id: 'north', x: 0, y: -10 },
        { id: 'west', x: -10, y: 0 },
        { id: 'south', x: 0, y: 10 },
      ],
      center
    )
    expect(order).toEqual(['north', 'east', 'south', 'west'])
  })

  it('draws a line only after both of its nodes are showing', () => {
    const links = [
      { id: 'topic-a', source: 'topic', target: 'a' },
      { id: 'topic-b', source: 'topic', target: 'b' },
    ]
    expect(linesBetweenShown(links, new Set(['topic']))).toEqual([])
    expect(linesBetweenShown(links, new Set(['topic', 'a']))).toEqual(['topic-a'])
  })

  it('stages a double bubble as topics, then shared nodes, then differences', () => {
    const order = doubleBubbleRevealOrder([
      { id: 'right-1', role: 'rightDiff', index: 0 },
      { id: 'share-b', role: 'similarity', index: 1 },
      { id: 'left-0', role: 'leftDiff', index: 0 },
      { id: 'share-a', role: 'similarity', index: 0 },
      { id: 'left-1', role: 'leftDiff', index: 1 },
    ])
    expect(order.similarities).toEqual(['share-a', 'share-b'])
    expect(order.differences).toEqual(['left-0', 'right-1', 'left-1'])
  })

  it('orders a double bubble from where the bubbles sit in the window', () => {
    const order = doubleBubbleWindowOrder(
      [
        { id: 'right-topic', x: 400, y: 200 },
        { id: 'left-topic', x: 120, y: 200 },
      ],
      [
        { id: 'right-low', x: 520, y: 280 },
        { id: 'share-low', x: 260, y: 300 },
        { id: 'left-high', x: 40, y: 80 },
        { id: 'share-high', x: 250, y: 90 },
        { id: 'right-high', x: 510, y: 70 },
        { id: 'left-low', x: 30, y: 290 },
      ]
    )
    expect(order).toEqual({
      similarities: ['share-high', 'share-low'],
      differences: ['left-high', 'right-high', 'left-low', 'right-low'],
    })
    expect(
      doubleBubbleWindowOrder(
        [
          { id: 'left-topic', x: 10, y: 10 },
          { id: 'right-topic', x: 12, y: 10 },
        ],
        [{ id: 'share', x: 11, y: 40 }]
      )
    ).toBeNull()
  })

  it('reads a tree map as the topic, then each category with its members', () => {
    const plan = treeMapRevealPlan([
      { id: 'tree-topic', type: 'topic', text: '动物' },
      { id: 'dimension-label', type: 'label', text: '种类' },
      {
        id: 'birds',
        type: 'branch',
        text: '鸟',
        data: { nodeType: 'branch', categoryIndex: 1 },
      },
      {
        id: 'robin',
        type: 'branch',
        text: '知更鸟',
        data: { nodeType: 'leaf', categoryIndex: 1, leafIndex: 0, parentCategoryId: 'birds' },
      },
      {
        id: 'fish',
        type: 'branch',
        text: '鱼',
        data: { nodeType: 'branch', categoryIndex: 0 },
      },
      {
        id: 'carp',
        type: 'branch',
        text: '鲤鱼',
        data: { nodeType: 'leaf', categoryIndex: 0, leafIndex: 0, parentCategoryId: 'fish' },
      },
    ])
    expect(plan.opening).toEqual(['tree-topic', 'dimension-label'])
    expect(plan.groups).toEqual([
      { categoryId: 'fish', memberIds: ['carp'] },
      { categoryId: 'birds', memberIds: ['robin'] },
    ])
  })

  it('builds the three demo slides', () => {
    const steps = mindGlassDemoSteps(4)
    expect(steps.map((step) => step.glasses_reveal)).toEqual(['', 'clockwise', 'stages'])
    expect(steps[0]?.glasses_line).toContain('Welcome to MindGlass demo')
    expect(steps[1]?.diagram_type).toBe('bubble_map')
    const attributes = steps[1]?.diagram_spec?.attributes
    expect(Array.isArray(attributes) ? attributes.length : 0).toBe(8)
    expect(steps[2]?.diagram_type).toBe('double_bubble_map')
    expect(steps[2]?.position).toBe(6)
  })
})

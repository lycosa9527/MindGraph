import { describe, expect, it } from 'vitest'

import { loadConceptMapSpec } from '@/stores/specLoader/conceptMap'
import { foldLegacyConceptMapToNovak } from '@/stores/specLoader/legacyConceptMapNovak'
import { loadSpecForDiagramType } from '@/stores/specLoader'

describe('legacy concept map fold to Novak', () => {
  it('turns labeled concept-to-concept edges into linking-phrase nodes', () => {
    const folded = foldLegacyConceptMapToNovak({
      nodes: [
        { id: 'topic', text: '水循环', type: 'topic', position: { x: 0, y: 0 } },
        { id: 'concept-0', text: '蒸发', type: 'branch', position: { x: 0, y: 120 } },
      ],
      connections: [
        {
          id: 'conn-0',
          source: 'topic',
          target: 'concept-0',
          label: '包括',
          arrowheadDirection: 'target',
        },
      ],
    })

    const phrase = folded.nodes.find((node) => node.type === 'linking_phrase')
    expect(phrase?.text).toBe('包括')
    expect(folded.connections).toHaveLength(2)
    expect(folded.connections.every((conn) => !(conn.label ?? '').trim())).toBe(true)
    expect(folded.nodes.find((node) => node.id === 'topic')?.data?.novakRole).toBe(
      'focus_question'
    )
  })

  it('loads a legacy {topic, concepts, relationships} spec as a Novak canvas', () => {
    const loaded = loadConceptMapSpec({
      topic: '水',
      concepts: ['冰'],
      relationships: [{ from: '水', to: '冰', label: '凝固成' }],
    })
    expect(loaded.nodes.some((node) => node.type === 'linking_phrase' && node.text === '凝固成')).toBe(
      true
    )
    expect(loaded.connections.every((conn) => !(conn.label ?? '').trim())).toBe(true)
  })

  it('folds a saved persist spec that still stores relationship labels on edges', () => {
    const loaded = loadSpecForDiagramType(
      {
        type: 'concept_map',
        nodes: [
          { id: 'topic', text: '生态系统', type: 'topic' },
          { id: 'concept-0', text: '生产者', type: 'branch' },
        ],
        connections: [{ id: 'e1', source: 'topic', target: 'concept-0', label: '包含' }],
      },
      'concept_map'
    )
    expect(loaded.nodes.some((node) => node.type === 'linking_phrase' && node.text === '包含')).toBe(
      true
    )
  })
})

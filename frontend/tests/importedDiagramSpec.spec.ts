import { describe, expect, it } from 'vitest'

import {
  CONCEPT_MAP_MG_ON_OTHER_TYPE,
  OTHER_MG_ON_CONCEPT_MAP,
  conceptMapCanvasImportMismatchKey,
  isValidImportedDiagramSpec,
} from '@/utils/importedDiagramSpec'

const persistConceptMap = {
  type: 'concept_map',
  focus_question: '为什么地球上会有四季变化？',
  nodes: [
    { id: 'topic', text: '为什么地球上会有四季变化？', type: 'topic' },
    { id: 'c1', text: '地球公转', type: 'branch' },
  ],
  connections: [{ id: 'e1', source: 'topic', target: 'c1' }],
}

describe('isValidImportedDiagramSpec', () => {
  it('accepts a Novak concept-map persist spec', () => {
    expect(isValidImportedDiagramSpec(persistConceptMap)).toBe(true)
  })

  it('still accepts a CmapTools concept-map template', () => {
    expect(
      isValidImportedDiagramSpec({
        type: 'concept_map',
        topic: '四季',
        concepts: ['地球公转'],
        relationships: [{ from: '四季', to: '地球公转', label: '由于' }],
      })
    ).toBe(true)
  })

  it('rejects a concept map with neither persist nodes nor a template', () => {
    expect(isValidImportedDiagramSpec({ type: 'concept_map', topic: '四季' })).toBe(false)
  })
})

describe('conceptMapCanvasImportMismatchKey', () => {
  it('blocks a concept-map file on another diagram type', () => {
    expect(conceptMapCanvasImportMismatchKey('concept_map', 'mindmap')).toBe(
      CONCEPT_MAP_MG_ON_OTHER_TYPE
    )
  })

  it('blocks another diagram type on a concept-map canvas', () => {
    expect(conceptMapCanvasImportMismatchKey('mind_map', 'concept_map')).toBe(
      OTHER_MG_ON_CONCEPT_MAP
    )
  })

  it('allows a matching concept-map import', () => {
    expect(conceptMapCanvasImportMismatchKey('concept_map', 'concept_map')).toBeNull()
  })

  it('allows other types to keep their current cross-import behavior', () => {
    expect(conceptMapCanvasImportMismatchKey('circle_map', 'mindmap')).toBeNull()
  })
})

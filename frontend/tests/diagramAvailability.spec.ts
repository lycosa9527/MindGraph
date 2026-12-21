import type { LocationQuery } from 'vue-router'

import { describe, expect, it } from 'vitest'

import {
  canLoadComingSoonBlankCanvas,
  galleryPathForCanvasRoute,
  isComingSoonNewCanvasQuery,
  isDiagramTypeComingSoon,
  shouldRejectComingSoonBlankCanvas,
} from '@/config/diagramAvailability'
import { isLandingDiagramComingSoon } from '@/config/landingQuickAccess'

function query(partial: Record<string, string | string[] | undefined>): LocationQuery {
  return partial as LocationQuery
}

describe('diagram availability', () => {
  it('closes concept map and leaves the other gallery types open', () => {
    expect(isLandingDiagramComingSoon('concept_map')).toBe(true)
    expect(isDiagramTypeComingSoon('concept_map')).toBe(true)
    expect(isDiagramTypeComingSoon('mindmap')).toBe(false)
    expect(isDiagramTypeComingSoon('mind_map')).toBe(false)
    expect(isDiagramTypeComingSoon(null)).toBe(false)
  })

  it('blocks a blank concept-map query and keeps saved or reset sessions', () => {
    expect(isComingSoonNewCanvasQuery(query({ type: 'concept_map' }))).toBe(true)
    expect(isComingSoonNewCanvasQuery(query({ type: 'concept_map', diagramId: 'abc' }))).toBe(false)
    expect(isComingSoonNewCanvasQuery(query({ type: 'mindmap' }))).toBe(false)
    expect(shouldRejectComingSoonBlankCanvas(query({ type: 'concept_map' }), null)).toBe(true)
    expect(shouldRejectComingSoonBlankCanvas(query({ type: 'concept_map' }), 'mindmap')).toBe(true)
    expect(shouldRejectComingSoonBlankCanvas(query({ type: 'concept_map' }), 'concept_map')).toBe(
      false
    )
    expect(canLoadComingSoonBlankCanvas('concept_map', 'concept_map')).toBe(true)
    expect(canLoadComingSoonBlankCanvas('mindmap', null)).toBe(true)
  })

  it('returns the matching gallery path for desktop and mobile canvas routes', () => {
    expect(galleryPathForCanvasRoute('/canvas')).toBe('/mindgraph')
    expect(galleryPathForCanvasRoute('/m/canvas')).toBe('/m/mindgraph')
  })
})

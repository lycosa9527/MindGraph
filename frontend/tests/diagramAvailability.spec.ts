import type { LocationQuery } from 'vue-router'

import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it } from 'vitest'

import {
  canLoadComingSoonBlankCanvas,
  galleryPathForCanvasRoute,
  isComingSoonNewCanvasQuery,
  isDiagramTypeComingSoon,
  shouldRejectComingSoonBlankCanvas,
} from '@/config/diagramAvailability'
import { isLandingDiagramComingSoon } from '@/config/landingQuickAccess'
import { useFeatureFlagsStore } from '@/stores/featureFlags'

function query(partial: Record<string, string | string[] | undefined>): LocationQuery {
  return partial as LocationQuery
}

describe('diagram availability', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('closes concept map and leaves the other gallery types open', () => {
    expect(isLandingDiagramComingSoon('concept_map')).toBe(true)
    expect(isDiagramTypeComingSoon('concept_map')).toBe(true)
    expect(isDiagramTypeComingSoon('mindmap')).toBe(false)
    expect(isDiagramTypeComingSoon('mind_map')).toBe(false)
    expect(isDiagramTypeComingSoon(null)).toBe(false)
  })

  it('opens concept map when FEATURE_CONCEPT_MAP is on', () => {
    const store = useFeatureFlagsStore()
    store.flags = {
      external_base_url: '',
      feature_showcase: false,
      feature_zhihui: false,
      feature_knowledge_space: false,
      feature_library: false,
      feature_smart_response: false,
      feature_teacher_usage: false,
      feature_workshop_chat: false,
      feature_markets: false,
      feature_mindbot: false,
      feature_mindmate_export: false,
      feature_kitty_agent: true,
      feature_auth_pixel_battle: false,
      feature_test_server_banner: false,
      feature_wechat_login: false,
      feature_dingtalk_login: false,
      feature_word_addin: false,
      feature_thinking_coins: false,
      feature_concept_map: true,
      workshop_chat_preview_org_ids: [],
      feature_org_access: {},
    }
    expect(isLandingDiagramComingSoon('concept_map')).toBe(false)
    expect(isDiagramTypeComingSoon('concept_map')).toBe(false)
    expect(isComingSoonNewCanvasQuery(query({ type: 'concept_map' }))).toBe(false)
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

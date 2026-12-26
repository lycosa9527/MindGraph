import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import {
  QUICK_ACCESS_DEFAULT_HEIGHT_PX,
  QUICK_ACCESS_DEFAULT_WIDTH_PX,
  QUICK_ACCESS_MIN_HEIGHT_PX,
  QUICK_ACCESS_MIN_WIDTH_PX,
  QUICK_ACCESS_SPEC_REPLAY_MS,
  clampQuickAccessFrame,
  defaultQuickAccessRemoteFrame,
  nextQuickAccessPromptOverrides,
  parseQuickAccessPromptOverrides,
  parseQuickAccessRemotePersisted,
  parseQuickAccessSpecCache,
  quickAccessReplaceNeedsConfirm,
  quickAccessReplayPhase,
  resizeQuickAccessFrame,
  resolveQuickAccessDiagramOpen,
  resolveQuickAccessPromptText,
  resolveQuickAccessSavedSpec,
  savedSpecForPrompt,
} from '@/composables/sidebar/quickAccessRemoteModel'
import {
  LANDING_PROMPT_EXAMPLE_KEYS,
  advancedDiagramCards,
  eightThinkingMapCards,
  isLandingDiagramComingSoon,
  quickAccessDiagramCards,
} from '@/config/landingQuickAccess'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(rel: string): string {
  return readFileSync(resolve(root, rel), 'utf8')
}

describe('quick access remote', () => {
  it('lists the ten landing diagrams in gallery order', () => {
    expect(eightThinkingMapCards).toHaveLength(8)
    expect(advancedDiagramCards.map((card) => card.type)).toEqual(['mindmap', 'concept_map'])
    expect(quickAccessDiagramCards.map((card) => card.type)).toEqual([
      'circle_map',
      'bubble_map',
      'double_bubble_map',
      'tree_map',
      'brace_map',
      'flow_map',
      'multi_flow_map',
      'bridge_map',
      'mindmap',
      'concept_map',
    ])
    expect(readSrc('src/components/mindgraph/InternationalLanding.vue')).toContain(
      'eightThinkingMapCards'
    )
    expect(readSrc('src/components/mindgraph/InternationalLanding.vue')).toContain(
      'advancedDiagramCards'
    )
    expect(isLandingDiagramComingSoon('concept_map')).toBe(true)
    expect(readSrc('src/config/landingQuickAccess.ts')).toContain('getFeatureConceptMap')
    expect(isLandingDiagramComingSoon('mindmap')).toBe(false)
    expect(readSrc('src/components/mindgraph/InternationalLanding.vue')).toContain(
      'landing.diagramGrid.comingSoon'
    )
    expect(readSrc('src/components/mindgraph/InternationalLanding.vue')).toContain('is-coming-soon')
    expect(readSrc('src/pages/CanvasPage.vue')).toContain('shouldRejectComingSoonBlankCanvas')
    expect(readSrc('src/composables/mindgraph/useLandingGenerateGraph.ts')).toContain(
      'rejectComingSoonGeneration'
    )
  })

  it('reuses the six landing preset prompts', () => {
    expect([...LANDING_PROMPT_EXAMPLE_KEYS]).toEqual([
      'landing.international.example1',
      'landing.international.example2',
      'landing.international.example3',
      'landing.international.example4',
      'landing.international.example5',
      'landing.international.example6',
    ])
    const landing = readSrc('src/components/mindgraph/InternationalLanding.vue')
    expect(landing).toContain('executeLandingPrompt')
    expect(landing).toContain('LANDING_PROMPT_EXAMPLE_KEYS')
  })

  it('pushes a new canvas, replaces an open one, and reloads the same blank type', () => {
    expect(
      resolveQuickAccessDiagramOpen({
        onCanvas: false,
        blankTypeQuery: null,
        targetType: 'bubble_map',
      })
    ).toBe('push')
    expect(
      resolveQuickAccessDiagramOpen({
        onCanvas: true,
        blankTypeQuery: null,
        targetType: 'bubble_map',
      })
    ).toBe('replace')
    expect(
      resolveQuickAccessDiagramOpen({
        onCanvas: true,
        blankTypeQuery: 'circle_map',
        targetType: 'tree_map',
      })
    ).toBe('replace')
    expect(
      resolveQuickAccessDiagramOpen({
        onCanvas: true,
        blankTypeQuery: 'flow_map',
        targetType: 'flow_map',
      })
    ).toBe('reload')
    expect(quickAccessReplaceNeedsConfirm(false, true)).toBe(false)
    expect(quickAccessReplaceNeedsConfirm(true, false)).toBe(false)
    expect(quickAccessReplaceNeedsConfirm(true, true)).toBe(true)
  })

  it('clamps size to the minimum and the viewport, and restores persisted width and height', () => {
    const grown = resizeQuickAccessFrame(40, 40, 20, 20, 1280, 800)
    expect(grown).toEqual({
      width: QUICK_ACCESS_MIN_WIDTH_PX,
      height: QUICK_ACCESS_MIN_HEIGHT_PX,
    })
    const capped = resizeQuickAccessFrame(1000, 40, 900, QUICK_ACCESS_DEFAULT_HEIGHT_PX, 1280, 800)
    expect(capped.width).toBe(1280 - 1000 - 16)
    expect(capped.height).toBe(QUICK_ACCESS_DEFAULT_HEIGHT_PX)

    const shrunk = clampQuickAccessFrame(
      { left: 1100, top: 700, width: 400, height: 500 },
      1280,
      800
    )
    expect(shrunk.left + shrunk.width).toBeLessThanOrEqual(1280 - 8)
    expect(shrunk.top + shrunk.height).toBeLessThanOrEqual(800 - 8)
    expect(shrunk.width).toBeGreaterThan(0)
    expect(shrunk.height).toBeGreaterThan(0)

    const parsed = parseQuickAccessRemotePersisted(
      JSON.stringify({
        left: 12,
        top: 24,
        width: 360,
        height: 480,
        hidden: false,
        tab: 'prompts',
      })
    )
    expect(parsed).toEqual({
      left: 12,
      top: 24,
      width: 360,
      height: 480,
      hidden: false,
      tab: 'prompts',
    })
    const fallback = defaultQuickAccessRemoteFrame(1440, 900)
    expect(fallback.width).toBe(QUICK_ACCESS_DEFAULT_WIDTH_PX)
    expect(fallback.height).toBe(QUICK_ACCESS_DEFAULT_HEIGHT_PX)
  })

  it('saves an edited inspiration prompt and restores the preset when cleared', () => {
    const parsed = parseQuickAccessPromptOverrides(
      JSON.stringify({
        'landing.international.example1': '  photosynthesis map  ',
        'landing.international.example2': '   ',
        other: 'skip',
      }),
      10000
    )
    expect(parsed).toEqual({
      'landing.international.example1': 'photosynthesis map',
    })
    const saved = nextQuickAccessPromptOverrides(
      {},
      'landing.international.example1',
      ' custom prompt ',
      '生成一张关于「光合作用」的思维导图',
      10000
    )
    expect(saved['landing.international.example1']).toBe('custom prompt')
    expect(resolveQuickAccessPromptText('landing.international.example1', 'preset', saved)).toBe(
      'custom prompt'
    )
    const cleared = nextQuickAccessPromptOverrides(
      saved,
      'landing.international.example1',
      'preset',
      'preset',
      10000
    )
    expect(cleared['landing.international.example1']).toBeUndefined()
    expect(resolveQuickAccessPromptText('landing.international.example1', 'preset', cleared)).toBe(
      'preset'
    )
  })

  it('replays a saved spec for the same prompt and ignores a changed one', () => {
    const cache = parseQuickAccessSpecCache(
      JSON.stringify({
        'landing.international.example1': {
          text: 'photosynthesis map',
          diagramType: 'mindmap',
          spec: { topic: 'photosynthesis' },
        },
        'landing.international.example2': {
          text: '   ',
          diagramType: 'mindmap',
          spec: { topic: 'blank' },
        },
        other: { text: 'skip', diagramType: 'mindmap', spec: { topic: 'nope' } },
      }),
      10000
    )
    expect(
      savedSpecForPrompt(cache, 'landing.international.example1', 'photosynthesis map')
    ).toEqual({
      text: 'photosynthesis map',
      diagramType: 'mindmap',
      spec: { topic: 'photosynthesis' },
    })
    expect(
      savedSpecForPrompt(cache, 'landing.international.example1', 'a different prompt')
    ).toBeNull()
    expect(cache['landing.international.example2']).toBeUndefined()
    const defaults = {
      'landing.international.example1': {
        diagramType: 'mindmap' as const,
        spec: { topic: '光合作用' },
      },
    }
    expect(
      resolveQuickAccessSavedSpec(
        {},
        defaults,
        'landing.international.example1',
        '生成一张关于「光合作用」的思维导图',
        '生成一张关于「光合作用」的思维导图'
      )?.spec
    ).toEqual({ topic: '光合作用' })
    expect(
      resolveQuickAccessSavedSpec(
        {},
        defaults,
        'landing.international.example1',
        '自定义主题',
        '生成一张关于「光合作用」的思维导图'
      )
    ).toBeNull()
    expect(quickAccessReplayPhase(0)).toBe('sending')
    expect(quickAccessReplayPhase(QUICK_ACCESS_SPEC_REPLAY_MS / 3)).toBe('waiting')
    expect(quickAccessReplayPhase((QUICK_ACCESS_SPEC_REPLAY_MS / 3) * 2)).toBe('streaming')
    expect(readSrc('src/components/sidebar/QuickAccessRemote.vue')).toContain(
      'playQuickAccessSpecReplay'
    )
    expect(readSrc('src/components/sidebar/QuickAccessRemote.vue')).toContain(
      'rememberQuickAccessSpec'
    )
  })

  it('is opened from both account menus and mounted on the app shell', () => {
    const footer = readSrc('src/components/sidebar/AppSidebarAccountFooter.vue')
    const app = readSrc('src/App.vue')
    const remote = readSrc('src/components/sidebar/QuickAccessRemote.vue')
    expect(footer.match(/sidebar\.quickAccessRemote/g)).toHaveLength(2)
    expect(footer).toContain('<el-dropdown-item @click="toggleQuickAccessRemote">')
    expect(footer).toContain('menuOnly')
    expect(app).toContain('<QuickAccessRemote')
    expect(app).toContain('quickAccessRemoteHidden')
    expect(app).toContain('useQuickAccessRemoteAccount')
    expect(readSrc('src/composables/sidebar/useQuickAccessRemote.ts')).toContain(
      'quick_access_remote_visible'
    )
    expect(readSrc('src/composables/sidebar/useQuickAccessRemote.ts')).toContain(
      'quick_access_prompt_overrides'
    )
    expect(readSrc('src/composables/sidebar/useQuickAccessRemote.ts')).toContain(
      'loadQuickAccessSpecs'
    )
    expect(remote).toContain('resolveQuickAccessSpec')
    expect(remote).toContain('quick-access-prompt-preloading')
    expect(remote).toContain('sidebar.quickAccessRemote.preloadingSpec')
    expect(app).toContain('showFloatingAccountMenu')
    expect(readSrc('src/components/sidebar/FloatingAccountMenu.vue')).toContain('menu-only')
    expect(readSrc('src/layouts/DefaultLayout.vue')).toContain('toggleQuickAccessRemote')
    expect(readSrc('src/components/workshop-chat/WorkshopPersonalMenu.vue')).toContain(
      'toggleQuickAccessRemote'
    )
    expect(remote).toContain('data-testid="quick-access-remote-resize"')
    expect(remote).toContain('executeLandingPrompt')
    expect(remote).toContain('quick-access-diagram-')
    expect(remote).toContain('DiagramPreviewSvg')
    expect(remote).toContain('@contextmenu="beginPromptEdit(key, $event)"')
    expect(remote).toContain('commitQuickAccessPromptEdit')
    expect(remote).toContain('LlmPhaseRing')
    expect(remote).toContain('runningPromptKey')
    expect(remote).toContain('data-testid="quick-access-remote-home"')
    expect(remote).toContain("router.push('/mindgraph')")
    expect(remote).toContain('canvas.ribbon.backToGallery')
    expect(remote).toContain('cancelInFlightGeneration')
    expect(remote).toContain('clearPromptRun')
    const remoteCss = readSrc('src/components/sidebar/quickAccessRemote.css')
    expect(remoteCss).toContain('qa-prompt-travel')
    expect(remoteCss).toContain('repeat(2, minmax(0, 1fr))')
    expect(remoteCss).toContain('repeat(5, minmax(3.4rem, 1fr))')
    expect(remoteCss).toContain('auto-fit')
  })
})

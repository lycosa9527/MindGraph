import { describe, expect, it } from 'vitest'

import {
  isMediaTrainingStep,
  shouldForceNavigate,
  trainingCanvasLocation,
  trainingStepLocation,
} from '@/composables/training/applyTrainingSnapshot'
import {
  addOverlay,
  applyModalKey,
  applyPageKey,
  blankPageStep,
  blankSlideStep,
  insertStepsAt,
  mergeSavedStepMeta,
  selectedIndexAfterRemove,
  stepSpotlight,
  syncTopicsCard,
  trainingCourseFingerprint,
  trainingCourseWriteBody,
  uploadedSlideSteps,
} from '@/composables/training/trainingBuilderSteps'
import {
  advancePlayCursor,
  canAdvancePlayCursor,
  canSteerLiveSnapshot,
} from '@/composables/training/trainingPlayCursor'
import { applyTrainingTopicToDiagram } from '@/composables/training/trainingTopicApply'
import {
  appendTopicOption,
  removeTopicOption,
  saveTopicDiagram,
} from '@/composables/training/trainingTopicCard'
import {
  TRAINING_TOPICS_DRAG,
  diagramTopicSlots,
  isTrainingTopicsDrag,
  isTrainingTopicsDrop,
  normalizeTopicOptions,
  stepHasDiagramTopics,
  stepUsesDualTopics,
  topicGenerateRequest,
} from '@/composables/training/trainingTopicOptions'
import { hasTrainingLivePreview } from '@/config/trainingPageLive'
import {
  TRAINING_PAGES,
  trainingModuleKey,
  trainingPagePath,
  visibleTrainingModules,
} from '@/config/trainingPages'
import {
  trainingFocusDef,
  trainingFocusOptions,
  trainingModalsForPage,
} from '@/config/trainingUiTargets'
import type { TrainingSnapshot } from '@/types/training'

function snapshot(overrides: Partial<TrainingSnapshot> = {}): TrainingSnapshot {
  return {
    state: 'live',
    session_id: 'sess-1',
    org_id: 10,
    seq: 5,
    diagram_type: 'double_bubble_map',
    topic_options: [],
    instructor_id: 1,
    instructor_name: 'Ada',
    course_id: '6f2a1c90-db01-4000-8000-00000000db01',
    step_index: 0,
    step: {
      position: 0,
      type: 'canvas',
      diagram_type: 'double_bubble_map',
    },
    ...overrides,
  }
}

describe('training course playback', () => {
  it('does not force-nav on slide or video steps', () => {
    const slide = snapshot({
      step: {
        position: 1,
        type: 'slide',
        asset_url: '/api/training/assets/courses/x/slides/a.png',
        pull_users: true,
      },
      diagram_type: null,
    })
    expect(isMediaTrainingStep(slide)).toBe(true)
    expect(shouldForceNavigate(slide, 4)).toBe(false)
  })

  it('keeps a live canvas slide on the 16:9 stage', () => {
    expect(shouldForceNavigate(snapshot(), 4)).toBe(false)
    expect(
      shouldForceNavigate(
        snapshot({
          course_id: null,
          step: null,
          diagram_type: 'mindmap',
        }),
        4
      )
    ).toBe(true)
  })

  it('pulls teachers to a selected app page when the box is checked', () => {
    const landing = snapshot({
      diagram_type: null,
      step: {
        position: 0,
        type: 'page',
        page_key: 'mindgraph',
        pull_users: true,
      },
    })
    expect(shouldForceNavigate(landing, 4)).toBe(true)
    expect(trainingStepLocation('/library', landing)).toEqual({ path: '/mindgraph' })
    expect(trainingStepLocation('/mindgraph', landing)).toEqual({ path: '/mindgraph' })
    expect(trainingStepLocation('/mindmate', landing)).toEqual({ path: '/mindgraph' })
    expect(trainingPagePath('/m/home', 'mindgraph')).toBe('/m/mindgraph')
    expect(trainingPagePath('/mindgraph', 'mindgraph')).toBe('/mindgraph')
    expect(trainingPagePath('/mindmate', 'mindgraph')).toBe('/mindgraph')
    expect(trainingPagePath('/library', 'library')).toBe('/library')
    expect(trainingCanvasLocation('/mindgraph', 'double_bubble_map')).toEqual({
      path: '/canvas',
      query: { type: 'double_bubble_map' },
    })
    expect(hasTrainingLivePreview('mindgraph')).toBe(true)
    expect(hasTrainingLivePreview('canvas')).toBe(true)
    expect(hasTrainingLivePreview('auth')).toBe(true)
    expect(hasTrainingLivePreview('mindmate')).toBe(true)
    expect(hasTrainingLivePreview('library')).toBe(true)
    expect(TRAINING_PAGES.map((page) => page.key)).toEqual(
      expect.arrayContaining([
        'auth',
        'mindgraph',
        'canvas',
        'mindmate',
        'library',
        'thinking-coins',
      ])
    )
    const register = snapshot({
      diagram_type: null,
      step: { position: 0, type: 'page', page_key: 'auth', pull_users: true },
    })
    expect(trainingStepLocation('/mindgraph', register)).toEqual({
      path: '/auth',
      query: { training: '1' },
    })
    expect(trainingCanvasLocation('/library', 'mind_map')).toEqual({
      path: '/canvas',
      query: { type: 'mindmap' },
    })
  })

  it('keeps a closed catalog of landing cards and language-settings buttons', () => {
    const cards = trainingFocusOptions('mindgraph', null)
    expect(cards.some((item) => item.key === 'diagram-double_bubble_map')).toBe(true)
    expect(trainingFocusOptions('mindgraph', 'language-settings').map((item) => item.key)).toEqual(
      []
    )
    expect(trainingFocusOptions('auth', null).map((item) => item.key)).toEqual([
      'auth-login',
      'auth-register',
    ])
    expect(trainingFocusOptions('canvas', null).map((item) => item.key)).toEqual([
      'canvas-add',
      'canvas-delete',
    ])
    expect(trainingFocusDef('auth-register')?.activateOnApply).toBe(true)
    expect(trainingFocusDef('canvas-add')?.activateOnApply).toBeFalsy()
  })

  it('drops a page button when the slide leaves that page', () => {
    const step = blankPageStep(0)
    step.focus_key = 'diagram-mindmap'
    applyPageKey(step, 'mindmate')
    expect(step.focus_key).toBeNull()
    applyModalKey(step, 'language-settings')
    applyPageKey(step, 'mindgraph')
    step.focus_key = 'mindmap-v2'
    applyModalKey(step, null)
    expect(step.focus_key).toBeNull()
  })

  it('matches topic fields to the diagram on the slide', () => {
    const bubble = blankPageStep(0)
    applyPageKey(bubble, 'canvas')
    expect(bubble.diagram_type).toBe('double_bubble_map')
    expect(stepUsesDualTopics(bubble)).toBe(true)
    expect(diagramTopicSlots('double_bubble_map')).toEqual(['itemA', 'itemB'])
    expect(stepHasDiagramTopics(bubble)).toBe(true)
    bubble.layout = 'title-slide'
    expect(stepHasDiagramTopics(bubble)).toBe(false)
    bubble.layout = null
    bubble.diagram_type = 'mindmap'
    expect(stepUsesDualTopics(bubble)).toBe(false)
    expect(diagramTopicSlots('mindmap')).toEqual(['theme'])
    bubble.diagram_type = 'tree_map'
    expect(stepUsesDualTopics(bubble)).toBe(true)
    expect(diagramTopicSlots('tree_map')).toEqual(['criterion', 'subject'])
    expect(
      topicGenerateRequest(
        { id: '1', label: '', item_a: 'ice', item_b: 'water' },
        'double_bubble_map'
      )
    ).toEqual({ topic: '对比ice和water', instructions: '' })
    expect(
      topicGenerateRequest({ id: '2', label: '', item_a: '生物', item_b: '动物' }, 'tree_map')
    ).toEqual({ topic: '动物', instructions: '按照生物分类' })
    expect(
      normalizeTopicOptions(
        [
          { id: '1', label: '', item_a: 'ice', item_b: 'water' },
          { id: '2', label: '', item_a: 'only-left', item_b: '' },
        ],
        true
      )
    ).toEqual([{ id: '1', label: 'ice vs water', item_a: 'ice', item_b: 'water', prompt: null }])
    expect(normalizeTopicOptions([{ id: '3', label: '', prompt: '密度' }], false)).toEqual([
      { id: '3', label: '密度', item_a: null, item_b: null, prompt: '密度' },
    ])
    const spec = { nodes: [{ id: 'left-topic' }] }
    expect(
      normalizeTopicOptions(
        [
          {
            id: '1',
            label: 'ice vs water',
            item_a: 'ice',
            item_b: 'water',
            spec,
            spec_key: 'ice\0water',
          },
        ],
        true
      )[0]?.spec
    ).toBe(spec)
    expect(
      normalizeTopicOptions(
        [
          {
            id: '1',
            label: 'ice vs water',
            item_a: 'ice',
            item_b: 'tea',
            spec,
            spec_key: 'ice\0water',
          },
        ],
        true
      )[0]?.spec
    ).toBeUndefined()
  })

  it('adds a topic card when choices are saved and keeps its place', () => {
    const step = blankPageStep(0)
    step.topic_options = [{ id: '1', label: 'ice vs water', item_a: 'ice', item_b: 'water' }]
    syncTopicsCard(step)
    const card = step.overlays?.find((row) => row.kind === 'topics')
    expect(card).toMatchObject({ kind: 'topics', x: 16, y: 14 })
    if (!card) return
    card.x = 40
    syncTopicsCard(step)
    expect(step.overlays?.find((row) => row.kind === 'topics')).toMatchObject({
      id: card.id,
      x: 40,
    })
    step.topic_options = []
    syncTopicsCard(step)
    expect(step.overlays?.some((row) => row.kind === 'topics')).toBe(false)
  })

  it('adds and removes a topic set from the card', () => {
    const step = blankPageStep(0)
    step.diagram_type = 'double_bubble_map'
    expect(appendTopicOption(step, { left: 'ice', right: '', prompt: '' })).toBe(false)
    expect(appendTopicOption(step, { left: 'ice', right: 'water', prompt: '' })).toBe(true)
    expect(step.topic_options).toHaveLength(1)
    expect(step.overlays?.some((row) => row.kind === 'topics')).toBe(true)
    const id = step.topic_options?.[0]?.id || ''
    removeTopicOption(step, id)
    expect(step.topic_options).toHaveLength(0)
    expect(step.overlays?.some((row) => row.kind === 'topics')).toBe(false)
  })

  it('stores the current diagram on the topic set', () => {
    const step = blankPageStep(0)
    step.diagram_type = 'double_bubble_map'
    const picture = { nodes: [{ id: 'left-topic', text: 'ice' }] }
    step.diagram_spec = picture
    const option = {
      id: '1',
      label: 'ice vs water',
      item_a: 'ice',
      item_b: 'water',
    }
    step.topic_options = [option]
    expect(saveTopicDiagram(step, option)).toBe(true)
    expect(option.spec).toEqual(picture)
    expect(option.spec).not.toBe(step.diagram_spec)
    expect(option.spec_key).toBe('ice\0water')
    const empty = blankPageStep(1)
    empty.diagram_type = 'bubble_map'
    expect(saveTopicDiagram(empty, { id: '2', label: '密度', prompt: '密度' })).toBe(false)
  })

  it('keeps one topics overlay and moves it to the latest drop', () => {
    const step = blankPageStep(0)
    step.overlays = [{ kind: 'text', x: 10, y: 10, text: 'a' }]
    addOverlay(step, 'topics', { x: 10, y: 12 })
    const first = step.overlays.at(-1)?.id
    addOverlay(step, 'topics', { x: 41, y: 58 })
    expect(step.overlays.filter((row) => row.kind === 'topics')).toHaveLength(1)
    expect(step.overlays.at(-1)).toMatchObject({ kind: 'topics', x: 41, y: 58, id: first })
  })

  it('fills double-bubble topic nodes from a selected option', () => {
    const written: Record<string, string> = {}
    applyTrainingTopicToDiagram(
      {
        updateNode: (id, updates) => {
          written[id] = updates.text
          return true
        },
      },
      { id: '1', label: 'ice vs water', item_a: 'ice', item_b: 'water' }
    )
    expect(written).toEqual({ 'left-topic': 'ice', 'right-topic': 'water' })
  })

  it('writes a tree map subject onto the topic node', () => {
    const written: Record<string, string> = {}
    applyTrainingTopicToDiagram(
      {
        type: 'tree_map',
        updateNode: (id, updates) => {
          written[id] = updates.text
          return true
        },
      },
      { id: '1', label: '动物', item_a: '生物', item_b: '动物' },
      'tree_map'
    )
    expect(written).toEqual({ 'tree-topic': '动物' })
  })

  it('writes one keyword onto a bubble map', () => {
    const written: Record<string, string> = {}
    applyTrainingTopicToDiagram(
      {
        type: 'bubble_map',
        updateNode: (id, updates) => {
          written[id] = updates.text
          return true
        },
      },
      { id: '1', label: '密度', prompt: '密度' },
      'bubble_map'
    )
    expect(written).toEqual({ topic: '密度' })
  })

  it('recognizes a topics drag payload', () => {
    const transfer = {
      types: [TRAINING_TOPICS_DRAG, 'text/plain'],
      getData: (type: string) => (type === TRAINING_TOPICS_DRAG ? '1' : 'topics'),
    } as DataTransfer
    expect(isTrainingTopicsDrag(transfer)).toBe(true)
    expect(isTrainingTopicsDrop(transfer)).toBe(true)
    expect(
      isTrainingTopicsDrop({ types: ['text/plain'], getData: () => 'nope' } as DataTransfer)
    ).toBe(false)
  })

  it('starts a slide with empty speaker notes', () => {
    expect(blankPageStep(0).notes).toBe('')
  })

  it('adds a PPT image as a media slide that teachers follow', () => {
    const step = blankSlideStep(2)
    expect(step).toMatchObject({
      position: 2,
      type: 'slide',
      page_key: null,
      pull_users: true,
    })
  })

  it('inserts image slides at the current index and shifts the rest down', () => {
    const steps = [blankPageStep(0), blankPageStep(1), blankPageStep(2)]
    steps[2].focus_key = 'old-three'
    const created = uploadedSlideSteps(2, [
      { id: 'a1', url: '/api/training/assets/courses/x/slides/a.png' },
    ])
    const at = insertStepsAt(steps, 2, created)
    expect(at).toBe(2)
    expect(steps.map((step) => step.type)).toEqual(['page', 'page', 'slide', 'page'])
    expect(steps.map((step) => step.position)).toEqual([0, 1, 2, 3])
    expect(steps[2]?.asset_id).toBe('a1')
    expect(steps[2]?.asset_url).toContain('slides/a.png')
    expect(steps[3]?.focus_key).toBe('old-three')
  })

  it('saves title as a plain string, not a Vue ref', () => {
    const step = blankPageStep(0)
    step.page_key = 'auth'
    step.focus_key = 'auth-register'
    step.thumb_id = 'thumb-1'
    step.thumb_url = 'data:image/png;base64,aaaa'
    step.asset_url = 'data:image/png;base64,bbbb'
    const body = trainingCourseWriteBody('登录课', '备注', [step])
    const encoded = JSON.stringify(body)
    expect(encoded).not.toContain('__v_isRef')
    expect(encoded).not.toContain('data:image/png')
    expect(body.title).toBe('登录课')
    expect(body.steps[0]?.focus_key).toBe('auth-register')
    expect(body.steps[0]?.thumb_id).toBe('thumb-1')
    expect(body.steps[0]?.thumb_url).toBeUndefined()
  })

  it('fingerprints the course without volatile step ids', () => {
    const step = blankPageStep(0)
    step.overlays = [{ kind: 'text', x: 20, y: 18, text: '注册' }]
    const before = trainingCourseFingerprint('登录课', '', [step])
    step.id = 'server-1'
    expect(trainingCourseFingerprint('登录课', '', [step])).toBe(before)
    step.overlays[0].text = '邀请码'
    expect(trainingCourseFingerprint('登录课', '', [step])).not.toBe(before)
  })

  it('keeps the full-canvas flag in the saved course', () => {
    const step = blankPageStep(0)
    step.page_key = 'canvas'
    step.type = 'canvas'
    step.full_canvas = true
    const body = trainingCourseWriteBody('画布课', '', [step])
    expect(body.steps[0]?.full_canvas).toBe(true)
    const before = trainingCourseFingerprint('画布课', '', [step])
    step.full_canvas = false
    expect(trainingCourseFingerprint('画布课', '', [step])).not.toBe(before)
    expect(trainingCourseWriteBody('画布课', '', [step]).steps[0]?.full_canvas).toBe(false)
  })

  it('saves drag practice blanks with the course body', () => {
    const step = blankPageStep(0)
    step.interact = { mode: 'drag', blanks: [{ node_id: 'a', answer: '根' }], sequence_saved: true }
    const body = trainingCourseWriteBody('拖拽课', '', [step])
    expect(body.steps[0]?.interact).toEqual(step.interact)
  })

  it('merges saved step ids onto the live draft', () => {
    const local = [blankPageStep(0)]
    local[0].notes = '讲稿'
    mergeSavedStepMeta(local, [
      {
        ...blankPageStep(0),
        id: 'step-1',
        thumb_id: 'thumb-1',
        thumb_url: '/api/training/assets/thumbs/a.png',
      },
    ])
    expect(local[0].id).toBe('step-1')
    expect(local[0].thumb_id).toBe('thumb-1')
    expect(local[0].notes).toBe('讲稿')
  })

  it('does not give a newly inserted slide another slide’s saved id', () => {
    const inserted = blankPageStep(0)
    const known = { ...blankPageStep(1), id: 'step-b', notes: '第二页' }
    mergeSavedStepMeta(
      [inserted, known],
      [{ ...blankPageStep(0), id: 'step-b', thumb_id: 'thumb-b' }]
    )
    expect(inserted.id).toBeUndefined()
    expect(known.id).toBe('step-b')
    expect(known.thumb_id).toBe('thumb-b')
  })

  it('keeps the account chip modals on every slide, and collab on MindGraph only', () => {
    const shell = [
      'october-update',
      'account',
      'language-settings',
      'thinking-coins',
      'product-roadmap',
      'login',
    ]
    const mindgraph = [...shell, 'online-collab']
    expect(trainingModalsForPage('mindgraph').map((modal) => modal.key)).toEqual(mindgraph)
    expect(trainingModalsForPage('canvas').map((modal) => modal.key)).toEqual(mindgraph)
    expect(trainingModalsForPage('mindmate').map((modal) => modal.key)).toEqual(shell)
    expect(trainingModalsForPage('library').map((modal) => modal.key)).toEqual(shell)
    const step = blankPageStep(0)
    applyPageKey(step, 'mindgraph')
    applyModalKey(step, 'account')
    applyPageKey(step, 'canvas')
    expect(step.modal_key).toBe('account')
    applyModalKey(step, 'online-collab')
    applyPageKey(step, 'mindmate')
    expect(step.modal_key).toBeNull()
  })

  it('treats the canvas as the MindGraph module and lists sidebar modules', () => {
    expect(blankPageStep(0).page_key).toBeNull()
    expect(trainingModuleKey('canvas')).toBe('mindgraph')
    expect(trainingModuleKey('mindmate')).toBe('mindmate')
    expect(trainingModuleKey(null)).toBeNull()
    const open = visibleTrainingModules(new Set(['library']), 'canvas')
    expect(open.map((page) => page.key)).toEqual([
      'mindgraph',
      'mindmate',
      'library',
      'voice-notes',
    ])
    expect(visibleTrainingModules(new Set(), 'zhihui').map((page) => page.key)).toContain('zhihui')
  })

  it('does not pull when the instructor released the room', () => {
    const stay = snapshot({
      pull_users: false,
      diagram_type: null,
      step: {
        position: 0,
        type: 'page',
        page_key: 'mindgraph',
      },
    })
    expect(shouldForceNavigate(stay, 4)).toBe(false)
  })

  it('places a role overlay that can sit on the page', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'role', { role: '11-clap' })
    expect(step.overlays).toMatchObject([{ kind: 'role', role: '11-clap', x: 82, y: 74, w: 18 }])
    expect(step.overlays?.[0]).not.toHaveProperty('step')
    addOverlay(step, 'role', { role: 'not-a-role' })
    expect(step.overlays?.[1]).toMatchObject({ kind: 'role', role: '01-look-here' })
  })

  it('places a spotlight overlay and keeps selection after deleting a slide', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'spotlight')
    expect(stepSpotlight(step)).toMatchObject({
      kind: 'spotlight',
      x: 50,
      y: 50,
      r: 1,
      shape: 'circle',
    })
    expect(selectedIndexAfterRemove(2, 0, 3)).toBe(1)
    expect(selectedIndexAfterRemove(0, 0, 2)).toBe(0)
    expect(selectedIndexAfterRemove(1, 1, 1)).toBe(0)
  })

  it('stamps an id on every new object so animation order can track it', () => {
    const step = blankPageStep(0)
    expect(step.overlays).toEqual([])
    addOverlay(step, 'spotlight')
    addOverlay(step, 'role', { role: '11-clap' })
    addOverlay(step, 'text', { text: 'hint' })
    addOverlay(step, 'arrow')
    expect(new Set(step.overlays?.map((row) => row.id)).size).toBe(4)
    expect(step.overlays?.map((row) => row.kind)).toEqual(['spotlight', 'role', 'text', 'arrow'])
  })

  it('keeps every uploaded mascot on the slide', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'role', { asset_id: 'mascot-a', src: '/a.webp', x: 88 })
    addOverlay(step, 'role', { asset_id: 'mascot-b', src: '/b.webp', x: 40 })
    expect(step.overlays).toMatchObject([
      { kind: 'role', asset_id: 'mascot-a', x: 88 },
      { kind: 'role', asset_id: 'mascot-b', x: 40 },
    ])
  })

  it('keeps both copies of a role on the slide', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'role', { role: '11-clap', depth: 'behind', x: 20, y: 80 })
    addOverlay(step, 'role', { role: '11-clap', depth: 'front', x: 60, y: 30 })
    expect(step.overlays).toMatchObject([
      { kind: 'role', role: '11-clap', depth: 'behind', x: 20 },
      { kind: 'role', role: '11-clap', depth: 'front', x: 60 },
    ])
  })

  it('advances preview to the next slide', () => {
    const first = blankPageStep(0)
    addOverlay(first, 'text', { text: 'a' })
    addOverlay(first, 'text', { text: 'b' })
    const second = blankPageStep(1)
    const deck = [first, second]
    expect(canAdvancePlayCursor(deck, 0, 1)).toBe(true)
    expect(advancePlayCursor(deck, 0, 1)).toBe(1)
    expect(advancePlayCursor(deck, 1, -1)).toBe(0)
    expect(canAdvancePlayCursor(deck, 0, -1)).toBe(false)
  })

  it('enables live pad prev/next from snapshot cursor, not the full deck', () => {
    const first = blankPageStep(0)
    const live = {
      state: 'live' as const,
      session_id: 's',
      org_id: 1,
      seq: 2,
      diagram_type: null,
      topic_options: [],
      instructor_id: 1,
      instructor_name: 'Ada',
      step: first,
      step_index: 0,
      step_count: 2,
    }
    expect(canSteerLiveSnapshot(live, -1)).toBe(false)
    expect(canSteerLiveSnapshot(live, 1)).toBe(true)
    live.step_index = 1
    expect(canSteerLiveSnapshot(live, -1)).toBe(true)
    expect(canSteerLiveSnapshot(live, 1)).toBe(false)
  })
})

import { describe, expect, it } from 'vitest'

import { addOverlay, blankPageStep } from '@/composables/training/trainingBuilderSteps'
import { diagramRevealOptions, readDiagramReveal } from '@/config/trainingDiagramReveal'
import {
  animColumnRows,
  animRoster,
  elementAnimShift,
  elementMotionMap,
  moveAnimOrder,
  nextAnimOrder,
  nodeAnimKey,
  overlayAnimCaption,
  pruneNodeAnims,
  readOverlayAnim,
  readStepAnim,
  shiftAnimOrder,
  writeStepAnim,
} from '@/config/trainingElementAnims'
import { galleryCardAnimNodes, galleryCardNodeId } from '@/config/trainingGalleryCards'

describe('slide object entrances', () => {
  it('names two text boxes apart and plays them in order', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'text', { form: 'box', text: '标题' })
    addOverlay(step, 'text', { form: 'box', text: '注释', stroke: '#f59e0b' })
    addOverlay(step, 'shape', { form: 'ellipse' })
    const overlays = step.overlays || []
    const title = overlays[0]
    const note = overlays[1]
    const shape = overlays[2]
    if (!title || !note || !shape || !title.id || !shape.id) {
      throw new Error('overlays missing')
    }
    expect(title.id).not.toBe(note.id)
    expect(overlayAnimCaption(title).detail).toBe('标题')
    expect(overlayAnimCaption(note).labelKey).toBe('training.builder.insertComment')
    title.anim = { effect: 'fly', duration: 500, order: 2 }
    shape.anim = { effect: 'appear', duration: 400, order: 1 }
    const map = elementMotionMap(step)
    expect(map[shape.id]?.delay).toBe(0)
    expect(map[title.id]?.delay).toBe(400)
    shiftAnimOrder(step, title.id, -1)
    expect(readOverlayAnim(title)?.order).toBe(0)
    expect(readOverlayAnim(shape)?.order).toBe(1)
    title.anim = { effect: 'fly', duration: 500, order: 2 }
    shape.anim = { effect: 'appear', duration: 400, order: 0 }
    note.anim = { effect: 'fade', duration: 300, order: 1 }
    moveAnimOrder(step, title.id, 0)
    expect(readOverlayAnim(title)?.order).toBe(0)
    expect(readOverlayAnim(shape)?.order).toBe(1)
    expect(readOverlayAnim(note)?.order).toBe(2)
    const replay = elementMotionMap(step)
    expect(replay[title.id]?.delay).toBe(0)
    expect(replay[shape.id]?.delay).toBe(500)
    expect(elementAnimShift(1000, 500)).toEqual({ dx: 60, dy: 25 })
    expect(elementAnimShift(500, 250)).toEqual({ dx: 30, dy: 12.5 })
  })
})

describe('diagram node entrances', () => {
  it('shares one play order with slide objects', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'text', { form: 'box', text: '标题' })
    const title = step.overlays?.[0]
    if (!title?.id) throw new Error('overlay missing')
    const nodes = [
      { id: 'n1', text: '圆圈图' },
      { id: 'n2', text: '气泡图' },
    ]
    expect(animColumnRows(animRoster(step, nodes), null)).toEqual([])
    expect(animColumnRows(animRoster(step, nodes), title.id).map((row) => row.id)).toEqual([
      title.id,
    ])
    expect(animRoster(step, nodes).map((row) => row.id)).toEqual([
      title.id,
      nodeAnimKey('n1'),
      nodeAnimKey('n2'),
    ])
    writeStepAnim(step, nodeAnimKey('n2'), { effect: 'zoom', duration: 500, order: 1 })
    writeStepAnim(step, title.id, { effect: 'fade', duration: 400, order: nextAnimOrder(step) })
    expect(step.node_anims).toEqual([{ node: 'n2', effect: 'zoom', duration: 500, order: 1 }])
    const roster = animRoster(step, nodes)
    expect(roster.map((row) => row.id)).toEqual([nodeAnimKey('n2'), title.id, nodeAnimKey('n1')])
    expect(roster[0]).toMatchObject({ labelKey: 'training.builder.animNode', detail: '气泡图' })
    const map = elementMotionMap(step)
    expect(map[nodeAnimKey('n2')]?.delay).toBe(0)
    expect(map[title.id]?.delay).toBe(500)
    moveAnimOrder(step, title.id, 0)
    expect(readStepAnim(step, title.id)?.order).toBe(0)
    expect(readStepAnim(step, nodeAnimKey('n2'))?.order).toBe(1)
    writeStepAnim(step, nodeAnimKey('n2'), null)
    expect(step.node_anims).toEqual([])
  })

  it('lists each gallery card under its diagram name', () => {
    const step = blankPageStep(0)
    const cards = galleryCardAnimNodes()
    const bubble = cards.find((card) => card.id === galleryCardNodeId('bubble_map'))
    expect(bubble?.labelKey).toBe('landing.diagramGrid.bubble_map.title')
    const roster = animRoster(step, cards)
    expect(
      roster.find((row) => row.id === nodeAnimKey(galleryCardNodeId('bubble_map')))
    ).toMatchObject({
      labelKey: 'landing.diagramGrid.bubble_map.title',
      detail: '',
    })
    writeStepAnim(step, nodeAnimKey(galleryCardNodeId('bubble_map')), {
      effect: 'zoom',
      duration: 500,
      order: 0,
    })
    expect(step.node_anims?.[0]?.node).toBe(galleryCardNodeId('bubble_map'))
    expect(elementMotionMap(step)[nodeAnimKey(galleryCardNodeId('bubble_map'))]?.effect).toBe(
      'zoom'
    )
  })

  it('drops entrances for deleted nodes', () => {
    const step = blankPageStep(0)
    step.node_anims = [
      { node: 'keep', effect: 'fade', duration: 500, order: 0 },
      { node: 'gone', effect: 'fade', duration: 500, order: 1 },
    ]
    expect(pruneNodeAnims(step, ['keep'])).toBe(true)
    expect(step.node_anims.map((row) => row.node)).toEqual(['keep'])
    expect(pruneNodeAnims(step, ['keep'])).toBe(false)
  })

  it('offers the staged entrance for a double bubble map', () => {
    const step = blankPageStep(0)
    step.diagram_type = 'double_bubble_map'
    step.glasses_reveal = 'clockwise'
    expect(readDiagramReveal(step)).toEqual({ mode: 'stages', pace: 280 })
    expect(diagramRevealOptions('double_bubble_map').map((row) => row.value)).toEqual([
      '',
      'stages',
      'highlight',
    ])
    expect(diagramRevealOptions('bubble_map')[1]?.value).toBe('clockwise')
    step.diagram_type = 'tree_map'
    step.glasses_reveal = 'clockwise'
    expect(readDiagramReveal(step).mode).toBe('')
    step.glasses_reveal = 'tree-categories'
    expect(readDiagramReveal(step).mode).toBe('tree-categories')
    expect(diagramRevealOptions('tree_map').map((row) => row.value)).toEqual([
      '',
      'tree-groups',
      'tree-categories',
      'highlight',
    ])
  })
})

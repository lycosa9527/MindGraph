import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { type PlayerData, pageSource, themes } from '@/interactivePages/deck'
import { makeHandout } from '@/interactivePages/handout'
import { type PlayerPosition, mountPlayer } from '@/interactivePages/player.js'
import { TEACHER_BOOT_SCRIPT_ID, parseTeacherBootPage } from '@/teacher/bootPage'
import type { DiagramNode } from '@/types'

const nodes: DiagramNode[] = [
  { id: 'topic', type: 'topic', text: '电子发票' },
  { id: 'a', type: 'branch', text: '金额' },
  { id: 'b', type: 'branch', text: '税额：3.68' },
  { id: 'c', type: 'branch', text: '价税合计：65.00' },
]
const connections = [
  { id: '1', source: 'topic', target: 'a' },
  { id: '2', source: 'a', target: 'b' },
  { id: '3', source: 'a', target: 'c' },
]
const title = '电子发票 $& </script><img src=x>'
const spec = { nodes, connections, title }
const source = pageSource(title, 'mindmap', spec, nodes, connections, (key, p) =>
  p ? Object.values(p).join(' ') : key
)
const data: PlayerData = {
  theme: 'orbit',
  palette: themes.orbit.palette,
  labels: {
    previous: 'Previous',
    next: 'Next',
    notes: 'Notes',
    diagram: 'Diagram',
    back: 'Back',
    reveal: 'Reveal',
    overview: 'Overview',
    fullscreen: 'Fullscreen',
  },
  deck: {
    title,
    subtitle: 'Review',
    slides: [
      {
        title: 'Amounts?',
        layout: 'question',
        items: ['3.68', '65.00'],
        notes: 'Compare the two amounts',
      },
    ],
  },
}

describe('interactive page', () => {
  it('takes the local draft and the planner outline from the current diagram', () => {
    expect(source.draft.slides[0]).toMatchObject({
      title: '金额',
      layout: 'compare',
      items: ['税额：3.68', '价税合计：65.00'],
    })
    expect(source.outline).toContain('3.68')
    expect(source.outline).toContain('65.00')
    expect(source.spec).not.toBe(spec)
  })

  it('keeps the topic playable when the remaining diagram nodes are blank', () => {
    const draft = pageSource(
      '',
      'flow_map',
      {},
      [nodes[0], { ...nodes[1], text: '   ' }],
      [],
      (key) => key
    ).draft
    expect(draft.slides).toEqual([
      { title: '电子发票', layout: 'steps', items: ['电子发票'], notes: '' },
    ])
  })

  it('uses the same interactive player in preview and export, without parsing slide content as HTML', () => {
    const host = document.createElement('div')
    const canvas = document.createElement('div')
    const cleanup = mountPlayer(host, data, '', canvas)
    const root = host.shadowRoot as ShadowRoot
    const click = (selector: string) => (root.querySelector(selector) as HTMLButtonElement).click()
    const right = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
    try {
      expect(root.querySelector('h1')?.textContent).toBe(title)
      expect(root.querySelector('img')).toBeNull()
      click('.link')
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(0)
      right()
      expect(root.querySelector('.item:not([hidden]) .copy')?.textContent).toBe('3.68')
      click('.diagram')
      expect(canvas.inert).toBe(false)
      right()
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(1)
      click('.back')
      expect(canvas.inert).toBe(true)
      click('.reveal')
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(2)
      expect(root.querySelector('[aria-label="Next"]:disabled')).not.toBeNull()
      click('.note')
      expect(root.querySelector('.notes:not([hidden])')?.textContent).toBe(
        'Compare the two amounts'
      )
      click('.home')
      expect(root.querySelector('h1')?.textContent).toBe(title)
    } finally {
      cleanup()
    }
  })

  it('reports only playback changes and silently restores the displayed position on remount', () => {
    const host = document.createElement('div')
    const changes: PlayerPosition[] = []
    const onChange = (position: PlayerPosition) => changes.push(position)
    let cleanup = mountPlayer(host, data, '', undefined, { onChange })
    const root = host.shadowRoot as ShadowRoot
    const click = (selector: string) => (root.querySelector(selector) as HTMLButtonElement).click()
    const press = (key: string) => host.dispatchEvent(new KeyboardEvent('keydown', { key }))
    try {
      press('Home')
      press('ArrowLeft')
      expect(changes).toEqual([])
      const start = root.querySelector<HTMLButtonElement>('.start')
      click('.link')
      start?.click()
      press('ArrowRight')
      click('.note')
      expect(changes).toEqual([
        { index: 1, revealed: 0, notes: false },
        { index: 1, revealed: 1, notes: false },
        { index: 1, revealed: 1, notes: true },
      ])
      const reveal = root.querySelector<HTMLButtonElement>('.reveal')
      const note = root.querySelector<HTMLButtonElement>('.note')
      cleanup()
      expect(root.childNodes).toHaveLength(0)
      press('ArrowRight')
      reveal?.click()
      note?.click()
      expect(changes).toHaveLength(3)
      cleanup = mountPlayer(host, data, '', undefined, { initial: changes[2], onChange })
      expect(root.querySelector('.counter')?.textContent).toBe('02 / 02')
      expect(root.querySelector('h2')?.textContent).toBe('Amounts?')
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(1)
      expect(root.querySelector('.reveal')?.textContent).toContain('1 / 2')
      expect(root.querySelector('.note')?.getAttribute('aria-expanded')).toBe('true')
      expect(root.querySelector('.notes:not([hidden])')?.textContent).toBe(
        'Compare the two amounts'
      )
      click('.point[aria-current="true"]')
      expect(changes).toHaveLength(3)
      click('.reveal')
      press('ArrowRight')
      click('.note')
      press('Home')
      expect(changes.slice(3)).toEqual([
        { index: 1, revealed: 2, notes: true },
        { index: 1, revealed: 2, notes: false },
        { index: 0, revealed: 0, notes: false },
      ])
    } finally {
      cleanup()
    }
  })

  it('keeps controls usable after a rejected fullscreen request', async () => {
    const host = document.createElement('div')
    const original = Object.getOwnPropertyDescriptor(document, 'fullscreenEnabled')
    Object.defineProperty(document, 'fullscreenEnabled', { configurable: true, value: true })
    host.requestFullscreen = async () => {
      throw new TypeError('Fullscreen not allowed')
    }
    const cleanup = mountPlayer(host, data, '')
    try {
      const root = host.shadowRoot as ShadowRoot
      root.querySelector<HTMLButtonElement>('.fullscreen')?.click()
      await Promise.resolve()
      root.querySelector<HTMLButtonElement>('.start')?.click()
      expect(root.querySelector('h2')?.textContent).toBe('Amounts?')
    } finally {
      cleanup()
      if (original) Object.defineProperty(document, 'fullscreenEnabled', original)
      else Reflect.deleteProperty(document, 'fullscreenEnabled')
    }
  })

  it('bounds stale positions to the current deck and removes window controls on cleanup', () => {
    const host = document.createElement('div')
    const canvas = document.createElement('div')
    canvas.inert = false
    const changes: PlayerPosition[] = []
    const cleanup = mountPlayer(host, data, '', canvas, {
      initial: { index: 9, revealed: 42, notes: true },
      onChange: (position) => changes.push(position),
    })
    const root = host.shadowRoot as ShadowRoot
    const home = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Home' }))
    try {
      expect(root.querySelector('.counter')?.textContent).toBe('02 / 02')
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(2)
      expect(root.querySelector('.reveal[hidden]')?.textContent).toContain('2 / 2')
      expect(root.querySelector('[aria-label="Next"]:disabled')).not.toBeNull()
      root.querySelector<HTMLButtonElement>('.diagram')?.click()
      home()
      root.querySelector<HTMLButtonElement>('.back')?.click()
      expect(changes).toEqual([])
    } finally {
      cleanup()
    }
    home()
    expect(canvas.inert).toBe(false)
    expect(host.style.pointerEvents).toBe('')
    expect(changes).toEqual([])
  })

  it('respects the first step, missing notes and non-progressive slides', () => {
    const steps: PlayerData = {
      ...data,
      deck: {
        ...data.deck,
        slides: [
          { ...data.deck.slides[0], layout: 'steps', notes: '' },
          { ...data.deck.slides[0], layout: 'cards' },
        ],
      },
    }
    const host = document.createElement('div')
    const changes: PlayerPosition[] = []
    const cleanup = mountPlayer(host, steps, '', undefined, {
      initial: { index: 1, revealed: -5, notes: true },
      onChange: (position) => changes.push(position),
    })
    const root = host.shadowRoot as ShadowRoot
    try {
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(1)
      expect(root.querySelector('.note[hidden]')).not.toBeNull()
      expect(root.querySelector('.notes[hidden]')).not.toBeNull()
      root.querySelector<HTMLButtonElement>('.reveal')?.click()
      host.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
      expect(changes).toEqual([
        { index: 1, revealed: 2, notes: false },
        { index: 2, revealed: 0, notes: false },
      ])
      expect(root.querySelectorAll('.item:not([hidden])')).toHaveLength(2)
    } finally {
      cleanup()
    }
  })

  it.each(['', `<script type="application/json" id="${TEACHER_BOOT_SCRIPT_ID}">{}</script>`])(
    'adds one canvas boot payload and isolates diagram storage (placeholder: %s)',
    async (tag) => {
      const template = `<html><head>${tag}</head><body><div id="app"></div></body></html>`
      const exportFile = async () => {
        const file = makeHandout(template, source, data, 'zh')
        const doc = new DOMParser().parseFromString(await file.text(), 'text/html')
        expect(doc.querySelectorAll(`#${TEACHER_BOOT_SCRIPT_ID}`)).toHaveLength(1)
        expect(doc.querySelector('img')).toBeNull()
        expect(doc.querySelector('script[type=module]')?.textContent).toContain(
          'function mountPlayer'
        )
        expect(JSON.parse(doc.getElementById('mg-presentation-data')?.textContent || '')).toEqual(
          data
        )
        return parseTeacherBootPage(doc.getElementById(TEACHER_BOOT_SCRIPT_ID)?.textContent || '')
      }
      const a = await exportFile()
      const b = await exportFile()
      expect(a).toMatchObject({ title, spec, diagramType: 'mindmap', canvasOnly: true })
      expect(a?.storageId).not.toEqual(b?.storageId)
    }
  )

  const localTemplate = resolve('../openclaw/skills/mindgraph/examples/mindgraph-canvas.html')
  it.skipIf(!existsSync(localTemplate))(
    'packs the installed standalone teacher canvas',
    async () => {
      const html = await makeHandout(readFileSync(localTemplate, 'utf8'), source, data, 'zh').text()
      expect(html.match(/id="mindgraph-teacher-boot"/g)).toHaveLength(1)
      expect(html).toContain(`"spec":${JSON.stringify(source.spec).replaceAll('<', '\\u003c')}`)
      expect(html).toContain('id="mg-presentation-data"')
      expect(html).not.toContain('id="mindgraph-teacher-boot">{}')
    }
  )
})

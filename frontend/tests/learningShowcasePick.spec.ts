import { nextTick } from 'vue'
import { describe, expect, it } from 'vitest'

import { mountStage, thumb } from './learningShowcaseMount'

describe('showcase filmstrip', () => {
  it('keeps a single column and toggles selection order', async () => {
    const { host, app } = await mountStage()
    const list = host.querySelector('.ls-showcase__film-list') as HTMLElement
    expect(getComputedStyle(list).gridTemplateColumns).not.toMatch(/repeat\(2/)
    expect(list.style.gridTemplateColumns || '1fr').toContain('1fr')

    thumb(host, 0).click()
    thumb(host, 2).click()
    await nextTick()
    const selected = [...host.querySelectorAll<HTMLElement>('[data-testid="learning-showcase-thumb"]')]
    expect(selected[0]?.dataset.order).toBe('1')
    expect(selected[2]?.dataset.order).toBe('2')
    expect(selected[1]?.dataset.order).toBe('')

    thumb(host, 0).click()
    await nextTick()
    expect(selected[2]?.dataset.order).toBe('1')
    expect(selected[0]?.dataset.order).toBe('')

    const selectAll = host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-select-all"]')
    selectAll?.click()
    await nextTick()
    expect([...selected].every((node) => node.dataset.order !== '')).toBe(true)
    selectAll?.click()
    await nextTick()
    expect([...selected].every((node) => node.dataset.order === '')).toBe(true)
    app.unmount()
  })
})

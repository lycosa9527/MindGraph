import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { fetchSubmissionPreview } from '@/utils/learningSpaceApi'

import { mountStage, thumb } from './learningShowcaseMount'

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi',
  )
  return {
    ...actual,
    fetchSubmissionPreview: vi.fn(async (submissionId: number) => ({
      id: submissionId,
      preview_spec: { topic: '地球' },
      preview_diagram_type: 'mind_map',
      preview_title: '图',
    })),
  }
})

describe('showcase compare layout', () => {
  beforeEach(() => {
    vi.mocked(fetchSubmissionPreview).mockClear()
  })

  async function selectCount(host: HTMLElement, count: number): Promise<void> {
    for (let index = 0; index < count; index += 1) thumb(host, index).click()
    await nextTick()
  }

  it('fills the stage for one, two, and four works', async () => {
    const { host, app } = await mountStage()
    const grid = () => host.querySelector<HTMLElement>('[data-testid="learning-showcase-compare"]')

    await selectCount(host, 1)
    expect(host.querySelectorAll('[data-testid="learning-showcase-slide"]')).toHaveLength(1)
    expect(grid()?.style.gridTemplateColumns).toContain('repeat(1')

    thumb(host, 1).click()
    await nextTick()
    expect(grid()?.style.gridTemplateColumns).toContain('repeat(2')
    expect(grid()?.style.gridTemplateRows).toContain('repeat(1')

    thumb(host, 2).click()
    thumb(host, 3).click()
    await nextTick()
    expect(host.querySelectorAll('[data-testid="learning-showcase-slide"]')).toHaveLength(4)
    expect(grid()?.style.gridTemplateColumns).toContain('repeat(2')
    expect(grid()?.style.gridTemplateRows).toContain('repeat(2')

    const names = [...host.querySelectorAll('figcaption')].map((node) => node.textContent ?? '')
    expect(names[0]).toContain('学生1')
    app.unmount()
  })

  it('does not request the same preview twice', async () => {
    const { host, app } = await mountStage()
    await selectCount(host, 1)
    thumb(host, 0).click()
    await nextTick()
    thumb(host, 0).click()
    await nextTick()
    await vi.waitFor(() => {
      expect(vi.mocked(fetchSubmissionPreview).mock.calls.length).toBeGreaterThan(0)
    })
    const callsForFirst = vi.mocked(fetchSubmissionPreview).mock.calls.filter((call) => call[0] === 1)
    expect(callsForFirst).toHaveLength(1)
    app.unmount()
  })
})

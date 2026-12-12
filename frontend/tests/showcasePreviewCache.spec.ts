import { describe, expect, it, vi } from 'vitest'

import { createPreviewCache } from '@/composables/learningSpace/showcasePreviewCache'

describe('showcase preview cache', () => {
  it('loads each submission once and retries after a failure', async () => {
    const load = vi
      .fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue({ spec: { nodes: [] }, diagramType: 'mind_map', title: '图' })
    const cache = createPreviewCache(load)

    await expect(cache.get(4)).rejects.toThrow('offline')
    await expect(cache.get(4)).resolves.toMatchObject({ title: '图' })
    await expect(cache.get(4)).resolves.toMatchObject({ title: '图' })
    expect(load).toHaveBeenCalledTimes(2)
  })
})

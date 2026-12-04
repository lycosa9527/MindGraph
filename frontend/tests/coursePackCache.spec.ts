import { describe, expect, it, vi } from 'vitest'

import {
  beginCoursePack,
  courseAssetUrl,
  coursePack,
  formatPackSpeed,
  resetCoursePack,
  retryFailedCoursePack,
  runCoursePack,
} from '@/composables/training/coursePackCache'
import { apiRequest } from '@/utils/apiClient'

vi.mock('@/utils/apiClient', () => ({
  apiRequest: vi.fn(async () => new Response(new Uint8Array([1, 2, 3, 4]))),
}))

describe('course pack cache', () => {
  it('holds pack files until their bytes arrive, then serves a local url', async () => {
    resetCoursePack()
    expect(beginCoursePack('sess:course')).toBe(true)
    expect(courseAssetUrl('/api/training/assets/courses/a/slides/1.png')).toBe('')
    expect(courseAssetUrl('https://cdn.example/other.png')).toBe('https://cdn.example/other.png')
    await runCoursePack(['/api/training/assets/courses/a/slides/1.png'])
    expect(coursePack.phase).toBe('ready')
    expect(coursePack.done).toBe(1)
    expect(courseAssetUrl('/api/training/assets/courses/a/slides/1.png')).toMatch(/^blob:/)
    resetCoursePack()
  })

  it('fetches a missed file again without dropping the ones already stored', async () => {
    vi.mocked(apiRequest)
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(new Response(new Uint8Array([1, 2, 3, 4])))
    resetCoursePack()
    beginCoursePack('sess:course')
    const slide = '/api/training/assets/courses/a/slides/1.png'
    await runCoursePack([slide])
    expect(coursePack.phase).toBe('error')
    expect(coursePack.failed).toBe(1)
    await retryFailedCoursePack()
    expect(coursePack.phase).toBe('ready')
    expect(coursePack.failed).toBe(0)
    expect(courseAssetUrl(slide)).toMatch(/^blob:/)
    resetCoursePack()
  })

  it('formats a live speed', () => {
    expect(formatPackSpeed(0)).toBe('0 KB/s')
    expect(formatPackSpeed(1536)).toBe('1.5 KB/s')
    expect(formatPackSpeed(2.5 * 1024 * 1024)).toBe('2.5 MB/s')
  })
})

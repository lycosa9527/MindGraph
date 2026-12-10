import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiRequestJson } from '@/utils/apiClient'
import { loadMinutesDraft, requestSeminarMinutesDraft } from '@/utils/mindmateSeminarMinutes'

vi.mock('@/utils/apiClient', () => ({
  apiRequestJson: vi.fn(),
}))

describe('requestSeminarMinutesDraft', () => {
  beforeEach(() => {
    vi.mocked(apiRequestJson).mockReset()
  })

  it('posts the seminar slice to the minutes route', async () => {
    vi.mocked(apiRequestJson).mockResolvedValue({ text: '{"consensus":["先改导入"]}' })
    const text = await requestSeminarMinutesDraft('room 1', {
      zh: true,
      language: 'zh-hant',
      topic: '导入',
      goals: ['先改导入'],
      speakers: '王雅萱',
      observers: '',
      files: [],
      quotes: [],
      transcript: '王雅萱：先改导入',
    })
    expect(text).toBe('{"consensus":["先改导入"]}')
    const [url, options] = vi.mocked(apiRequestJson).mock.calls[0]
    expect(url).toBe('/api/mindmate/seminar/room%201/minutes')
    expect(options).toMatchObject({ method: 'POST' })
    const body = JSON.parse(String(options?.body)) as {
      transcript: string
      zh: boolean
      language: string
    }
    expect(body.zh).toBe(true)
    expect(body.language).toBe('zh-hant')
    expect(body.transcript).toBe('王雅萱：先改导入')
  })
})

const KEPT = {
  scope: '全部消息',
  body: '',
  topic: '导入',
  timeRange: '',
  speakers: [],
  observers: [],
  goals: [],
  consensus: ['先改导入'],
  open: [],
  materials: [],
  tasks: [],
  quotes: [],
  author: '教研助手',
  structured: true,
}

describe('loadMinutesDraft', () => {
  const key = 'mindmate.seminar.minutesDraft.room-1'

  beforeEach(() => {
    localStorage.removeItem(key)
    vi.mocked(apiRequestJson).mockReset()
  })

  it('uses the server card and drops the browser copy', async () => {
    localStorage.setItem(key, JSON.stringify({ ...KEPT, consensus: ['旧稿'] }))
    vi.mocked(apiRequestJson).mockResolvedValue({ draft: KEPT })
    const card = await loadMinutesDraft('room-1')
    expect(card?.consensus).toEqual(['先改导入'])
    expect(localStorage.getItem(key)).toBeNull()
    expect(vi.mocked(apiRequestJson)).toHaveBeenCalledTimes(1)
  })

  it('uploads a browser card when the server has none', async () => {
    localStorage.setItem(key, JSON.stringify(KEPT))
    vi.mocked(apiRequestJson)
      .mockResolvedValueOnce({ draft: null })
      .mockResolvedValueOnce({ draft: KEPT })
    const card = await loadMinutesDraft('room-1')
    expect(card?.consensus).toEqual(['先改导入'])
    expect(localStorage.getItem(key)).toBeNull()
    const [url, options] = vi.mocked(apiRequestJson).mock.calls[1]
    expect(url).toBe('/api/mindmate/seminar/room-1/minutes-draft')
    expect(options).toMatchObject({ method: 'PUT' })
  })
})

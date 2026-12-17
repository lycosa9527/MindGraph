import type { FragmentLoaderContext, HlsConfig, LoaderCallbacks } from 'hls.js'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { CdnSegmentLoader } from '@/utils/trainingCenterCdnSegment'

const context = {
  url: '/lesson/media/seg00000.ts',
  rangeStart: 0,
  rangeEnd: 0,
} as FragmentLoaderContext

function callbacks() {
  return {
    onSuccess: vi.fn(),
    onError: vi.fn(),
    onTimeout: vi.fn(),
  } as unknown as LoaderCallbacks<FragmentLoaderContext>
}

describe('lesson segment loader', () => {
  beforeEach(() => {
    vi.unstubAllGlobals()
  })

  it('fetches the signed CDN address without the session cookie', async () => {
    const signed =
      'https://media.mindspringedu.com/shared/training-center/lessons/a/seg00000.ts?sign=1'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ url: signed }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(new Response(new Uint8Array([1, 2, 3]), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const loader = new CdnSegmentLoader({} as HlsConfig)
    const pending = callbacks()
    loader.load(context, {} as never, pending)
    await vi.waitFor(() => expect(pending.onSuccess).toHaveBeenCalled())
    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      context.url,
      expect.objectContaining({ credentials: 'include', redirect: 'manual' })
    )
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      signed,
      expect.objectContaining({ credentials: 'omit' })
    )
    const response = pending.onSuccess.mock.calls[0][0]
    expect(response.url).toBe(signed)
    expect(new Uint8Array(response.data)).toEqual(new Uint8Array([1, 2, 3]))
  })

  it('uses the server body when the segment is not on the CDN', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(new Uint8Array([9]), {
        status: 200,
        headers: { 'content-type': 'video/mp2t' },
      })
    )
    vi.stubGlobal('fetch', fetchMock)
    const loader = new CdnSegmentLoader({} as HlsConfig)
    const pending = callbacks()
    loader.load(context, {} as never, pending)
    await vi.waitFor(() => expect(pending.onSuccess).toHaveBeenCalled())
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('requests a whole segment when hls.js leaves the range at zero', async () => {
    const signed = 'https://media.mindspringedu.com/seg00000.ts?sign=1'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ url: signed }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(new Response(new Uint8Array([1, 2, 3, 4]), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const loader = new CdnSegmentLoader({} as HlsConfig)
    const pending = callbacks()
    loader.load(context, {} as never, pending)
    await vi.waitFor(() => expect(pending.onSuccess).toHaveBeenCalled())
    const headers = fetchMock.mock.calls[1][1].headers as Record<string, string>
    expect(headers.Range).toBeUndefined()
    expect(new Uint8Array(pending.onSuccess.mock.calls[0][0].data)).toHaveLength(4)
  })

  it('requests an exclusive hls byte range', async () => {
    const signed = 'https://media.mindspringedu.com/seg00000.ts?sign=1'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ url: signed }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      )
      .mockResolvedValueOnce(new Response(new Uint8Array([9]), { status: 206 }))
    vi.stubGlobal('fetch', fetchMock)
    const loader = new CdnSegmentLoader({} as HlsConfig)
    const pending = callbacks()
    loader.load({ ...context, rangeStart: 16, rangeEnd: 32 }, {} as never, pending)
    await vi.waitFor(() => expect(pending.onSuccess).toHaveBeenCalled())
    expect(fetchMock.mock.calls[1][1].headers).toEqual({ Range: 'bytes=16-31' })
  })

  it('streams from the server when the CDN address cannot be fetched', async () => {
    const signed = 'https://media.mindspringedu.com/seg00000.ts?sign=1'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ url: signed }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      )
      .mockRejectedValueOnce(new TypeError('cors'))
      .mockResolvedValueOnce(new Response(new Uint8Array([7]), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const loader = new CdnSegmentLoader({} as HlsConfig)
    const pending = callbacks()
    loader.load(context, {} as never, pending)
    await vi.waitFor(() => expect(pending.onSuccess).toHaveBeenCalled())
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      context.url,
      expect.objectContaining({
        credentials: 'include',
        headers: { Accept: 'video/mp2t', 'X-MG-Segment-Source': 'origin' },
        redirect: 'manual',
      })
    )
    expect(new Uint8Array(pending.onSuccess.mock.calls[0][0].data)).toEqual(new Uint8Array([7]))
  })

  it('rejects a non-https segment address', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ url: 'http://media.example/seg00000.ts' }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    )
    vi.stubGlobal('fetch', fetchMock)
    const loader = new CdnSegmentLoader({} as HlsConfig)
    const pending = callbacks()
    loader.load(context, {} as never, pending)
    await vi.waitFor(() => expect(pending.onError).toHaveBeenCalled())
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
